import { ElMessage } from "element-plus"
import { defineStore } from "pinia"

import { useAuthStore } from "@/platform/hosts/auth"
import { readsRunning, useClusterStore } from "@/state/machines/cluster"
import { resumeNode } from "@/state/sessions/saved/historyRows"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useInstancesStore } from "@/state/sessions/instances"
import { useLocaleStore } from "@/platform/i18n/locale"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { useTabsStore } from "@/state/tabs/tabs"
import { sessionLabel } from "@/state/sessions/names/sessionLabels"
import { useSessionRenameStore } from "@/state/sessions/names/sessionRename"
import { noteRuns } from "@/state/sessions/lastRun"
import { fromSidebar } from "@/state/sessions/sidebarStart"
import { sessionAPI } from "@/platform/api/api"
import { translate } from "@/platform/i18n/i18n"
import { projectMoveMessage } from "@/state/sessions/projects/projectMove"
import { createChangePoller } from "@/platform/ws/serverChanges/poller"

const POLL_INTERVAL_MS = 5000
// The first list takes longer when the server reads its session files first.
const RUNNING_AFTER_MS = 400

export const useConversationsStore = defineStore("conversations", {
  state: () => ({
    rows: [],
    // Stands for the server's list these rows are; empty when they are not just that.
    _mark: "",
    // When the server said last what they are; a row that did not change is as new as that.
    readAt: 0,
    loading: false,
    // Whether this server has been asked once, with or without an answer.
    asked: false,
    // Whether the rows have every session that runs; the others may still be missing.
    runningKnown: false,
    _runningFetch: null,
    _pollInterval: null,
    _subscribers: 0,
    _inflightFetch: null,
    _queuedFetch: null,
    _fetchGeneration: 0,
    _scopeGeneration: 0,
    _hostScope: null,
    _unsubscribeHosts: null,
    _unsubscribeAuth: null,
    _resumePromises: {},
    _endPromises: {},
    _reportedMoveErrors: new Set(),
    _workspaceMove: null,
  }),

  getters: {
    isResuming: (state) => (id) => Boolean(state._resumePromises[`${state._hostScope}:${id}`]),
    liveRows: (state) => state.rows.filter((row) => row.is_live),
    /** Without the sessions a Gem lives in, whose own row stands for those. */
    ownRows: (state) => state.rows.filter((row) => !row.kept_by),
    /** The teams that have creatures at work in a project other than their own, without those among its `listed` sessions. */
    teamsIn:
      (state) =>
      (projectId, listed = []) => {
        const names = new Set(
          listed.flatMap((one) => [one, ...(one.parts || [])]).map((one) => one.name),
        )
        return state.rows.filter(
          (row) => !row.kept_by && row.also_in?.includes(projectId) && !names.has(row.saved_name),
        )
      },
    ownLiveRows: (state) => state.rows.filter((row) => row.is_live && !row.kept_by),
    keptRuntimeIds: (state) =>
      new Set(state.rows.filter((row) => row.is_live && row.kept_by).map((row) => row.runtime_id)),
    /** The running conversation of each saved session that has one, by the session's storage name. */
    liveBySavedName: (state) =>
      new Map(
        state.rows
          .filter((row) => row.is_live && row.runtime_id && row.saved_name)
          .map((row) => [row.saved_name, row]),
      ),
    isPwdChangePending:
      (state) =>
      (runtimeId, scope = getRuntimeScope()) =>
        Boolean(
          runtimeId &&
          state.rows.some(
            (row) =>
              row.is_live &&
              row._hostScope === scope &&
              (row.runtime_id || row.id) === runtimeId &&
              row.pwd_change_pending,
          ),
        ),
  },

  actions: {
    /**
     * Read what changed of the open conversations; resolves to `false` when the rows were
     * not brought up to date. `told`: the change feed has said that something did.
     */
    fetchAll({ force = false, told = false } = {}) {
      this._syncHostScope()
      if (this._workspaceMove) return Promise.resolve(false)
      if (this._queuedFetch) return this._queuedFetch
      if (this._inflightFetch) {
        // A session may have started since the ones that run were read.
        if (this.runningKnown) void this._fetchRunning()
        return force ? this._queueFetch() : this._inflightFetch
      }
      return this._startFetch({ told })
    },

    _startFetch({ told = false } = {}) {
      const generation = this._fetchGeneration
      const hostScope = this._hostScope
      const renameGeneration = useSessionRenameStore().generation
      this.loading = true
      const early = this.asked ? null : setTimeout(() => this._fetchRunning(), RUNNING_AFTER_MS)

      const task = (async () => {
        try {
          const ask = () =>
            sessionAPI.listOpen({ since: this._mark, ...(told ? { told: true } : {}) })
          const news = await (this.asked ? ask() : fromSidebar("open", ask))
          if (
            !this._ownsFetch(task, generation, hostScope) ||
            renameGeneration !== useSessionRenameStore().generation
          )
            return false
          this._take(news, hostScope)
          this.runningKnown = true
          noteRuns(this.liveRows)
          for (const { runtime_id, saved_name } of this.liveRows)
            useTabsStore().updateSurfaceMeta(runtime_id, { saved_name })
          this._warnMoveErrors(hostScope)
          return true
        } catch (err) {
          if (this._ownsFetch(task, generation, hostScope)) {
            console.error("Failed to fetch conversations:", err)
          }
          return false
        } finally {
          clearTimeout(early)
          if (this._inflightFetch === task) {
            this._inflightFetch = null
            this.asked = true
            this.runningKnown = true
            if (!this._queuedFetch) this.loading = false
          }
        }
      })()

      this._inflightFetch = task
      return task
    },

    /** Put in what the server says is different; a row that is not stays the same object. */
    _take(news, hostScope) {
      const list = Array.isArray(news) ? { mark: "", whole: true, rows: news, gone: [] } : news
      const { mark, whole, rows, gone } = list
      this._mark = mark
      this.readAt = Date.now()
      if (!whole && !rows.length && !gone.length) return
      const fresh = rows.map((row) => mapConversation(row, hostScope))
      const left = new Set([...gone, ...rows.map((row) => row.id)])
      const kept = whole ? [] : this.rows.filter((row) => !left.has(row.id))
      const at = (row) => row.last_active || ""
      this.rows = [...fresh, ...kept].sort(
        (a, b) => (at(a) < at(b)) - (at(a) > at(b)) || b.is_live - a.is_live,
      )
    },

    /** Until the first list is there: read the sessions that run, which needs no wait. */
    async _fetchRunning() {
      const list = this._inflightFetch
      if (this.asked || !list || this._runningFetch === list) return
      this._runningFetch = list
      const hostScope = this._hostScope
      try {
        const running = await sessionAPI.listOpen({ running: true })
        if (this.asked || this._inflightFetch !== list || hostScope !== this._hostScope) return
        this.rows = running.map((row) => mapConversation(row, hostScope))
        this.runningKnown = true
      } catch (err) {
        console.warn("The running sessions could not be read early:", err)
      } finally {
        if (this._runningFetch === list) this._runningFetch = null
      }
    },

    _queueFetch() {
      const current = this._inflightFetch
      const generation = this._fetchGeneration
      const hostScope = this._hostScope
      let queued
      queued = (async () => {
        await current
        if (generation !== this._fetchGeneration || hostScope !== this._hostScope) return false
        this._queuedFetch = null
        return this._startFetch()
      })().finally(() => {
        if (this._queuedFetch === queued) {
          this._queuedFetch = null
          if (!this._inflightFetch) this.loading = false
        }
      })
      this._queuedFetch = queued
      return queued
    },

    _warnMoveErrors(hostScope) {
      const reported = this._reportedMoveErrors
      for (const row of this.liveRows) {
        const error = row.pwd_change_error
        if (!error) continue
        const key = JSON.stringify([hostScope, row.runtime_id ?? row.id, error.code])
        if (reported.has(key)) continue
        reported.add(key)
        const t = (name) => translate(useLocaleStore().current || "en", name)
        ElMessage.warning(projectMoveMessage(t, error.code, error.detail))
      }
    },

    _ownsFetch(task, generation, hostScope) {
      return (
        this._inflightFetch === task &&
        generation === this._fetchGeneration &&
        hostScope === this._hostScope
      )
    },

    _syncHostScope() {
      const hostScope = getRuntimeScope()
      if (this._hostScope === null) {
        this._hostScope = hostScope
      } else if (this._hostScope !== hostScope) {
        this._invalidateFetches({ clearRows: true })
        this.asked = false
        this.runningKnown = false
        this._hostScope = hostScope
      }
      return hostScope
    },

    /** After a change made here: the next answer has every row again. */
    _invalidateListFetches() {
      this._mark = ""
      this._fetchGeneration++
      this._inflightFetch = null
      this._queuedFetch = null
      this.loading = false
    },

    _invalidateFetches({ clearRows = false } = {}) {
      this._invalidateListFetches()
      this._scopeGeneration++
      this._resumePromises = {}
      this._endPromises = {}
      this._workspaceMove = null
      if (clearRows) this.rows = []
    },

    beginWorkspaceMove(id, project) {
      const scope = this._syncHostScope()
      const row = this.rows.find((row) => row.id === id && row.is_live && row._hostScope === scope)
      const snapshot = { scope, row, token: Symbol(id) }
      this._workspaceMove = snapshot.token
      this.applyWorkspaceMove(id, {
        project: { id: project.id, name: project.name, above: project.above },
        pwd: project.path,
      })
      return snapshot
    },

    finishWorkspaceMove(snapshot, rollback = false) {
      if (this._syncHostScope() !== snapshot.scope || this._workspaceMove !== snapshot.token) return
      this._invalidateListFetches()
      if (rollback && snapshot.row)
        this.rows = this.rows.map((row) => (row.id === snapshot.row.id ? snapshot.row : row))
      this._workspaceMove = null
    },

    applyWorkspaceMove(id, move) {
      const scope = this._syncHostScope()
      const index = this.rows.findIndex(
        (row) => row.id === id && row.is_live && row._hostScope === scope,
      )
      if (index === -1) return
      this._invalidateListFetches()
      this.rows[index] = {
        ...this.rows[index],
        pwd: move.pwd,
        project: move.project,
        pwd_change_pending: Boolean(move.pwd_change_pending),
        pwd_change_error: null,
      }
    },

    markRuntimeStopped(runtimeId, expectedScope = null) {
      if (!runtimeId) return false
      const hostScope = this._syncHostScope()
      if (expectedScope !== null && expectedScope !== hostScope) return false
      // Invalidate any request that started before the successful Stop.
      // Its live snapshot must not resurrect the row after the local
      // liveness transition.
      this._invalidateListFetches()
      this.rows = this.rows.map((row) => {
        const matches = row.runtime_id === runtimeId || (row.is_live && row.id === runtimeId)
        if (!matches) return row
        return { ...row, runtime_id: null, is_live: false, status: "paused" }
      })
      return true
    },

    async resume(row) {
      const resumeScope = this._syncHostScope()
      if (row._hostScope && row._hostScope !== resumeScope) {
        throw new Error("Conversation belongs to a different host")
      }
      if (row.is_live && row.runtime_id) return row.runtime_id
      if (!row.saved_name) throw new Error("Conversation has no saved session to resume")

      const scopeGeneration = this._scopeGeneration
      const key = `${resumeScope}:${row.conversation_id || row.id}`
      if (this._endPromises[key]) throw new Error("Conversation is still ending")
      const existing = this._resumePromises[key]
      if (existing) return existing

      const task = (async () => {
        const tabs = useTabsStore()
        const instances = useInstancesStore()
        const runtimeId = await tabs.createSession({
          kind: "resume",
          sessionName: row.saved_name,
          converting: row.converts
            ? { label: sessionLabel({ ...row, preview: row.said_first }) || row.config_name }
            : undefined,
          attachMode: "none",
          onNode: resumeNode(row, "", useClusterStore().connected),
        })
        if (runtimeId === null) return null
        this._syncHostScope()
        if (scopeGeneration !== this._scopeGeneration || resumeScope !== this._hostScope) {
          throw new Error("Conversation host changed while resuming")
        }
        await Promise.all([instances.fetchAll(), this.fetchAll({ force: true })])
        this._syncHostScope()
        if (scopeGeneration !== this._scopeGeneration || resumeScope !== this._hostScope) {
          throw new Error("Conversation host changed while resuming")
        }
        return runtimeId
      })()

      this._resumePromises[key] = task
      try {
        return await task
      } finally {
        if (this._resumePromises[key] === task) delete this._resumePromises[key]
      }
    },

    async endConversation(row) {
      const endScope = this._syncHostScope()
      if (row._hostScope && row._hostScope !== endScope) {
        throw new Error("Conversation belongs to a different host")
      }
      const scopeGeneration = this._scopeGeneration
      const key = `${endScope}:${row.conversation_id || row.id}`
      if (this._resumePromises[key]) throw new Error("Conversation is still resuming")
      if (this._endPromises[key]) return this._endPromises[key]
      let task
      task = (async () => {
        const ended = await sessionAPI.endConversation(row.conversation_id || row.id)
        if (ended?.waiting?.length) await useClusterStore().refreshAway()
        this._syncHostScope()
        if (scopeGeneration !== this._scopeGeneration || endScope !== this._hostScope) {
          throw new Error("Conversation host changed while ending")
        }
        const instances = useInstancesStore()
        await Promise.all([instances.fetchAll(), this.fetchAll({ force: true })])
        this._syncHostScope()
        if (scopeGeneration !== this._scopeGeneration || endScope !== this._hostScope) {
          throw new Error("Conversation host changed while ending")
        }
        return ended
      })().finally(() => {
        if (this._endPromises[key] === task) delete this._endPromises[key]
      })
      this._endPromises[key] = task
      return task
    },

    async openSurface(row, surface) {
      const tabs = useTabsStore()
      const meta = { config_name: row.config_name, type: row.type }
      const waiting =
        useClusterStore().isCluster &&
        !row.is_live &&
        row.saved_name &&
        (await tabs.openWaiting(row.saved_name, row.node_id, [surface], meta))
      if (waiting) return row.saved_name
      const runtimeId = await this.resume(row)
      if (runtimeId === null) return null
      await tabs.openSurface(runtimeId, surface, meta)
      return runtimeId
    },

    startPolling() {
      this._subscribers++
      if (this._pollInterval !== null) return

      this._syncHostScope()
      const hosts = useHostsStore()
      const refreshScope = () => {
        const previousScope = this._hostScope
        const nextScope = this._syncHostScope()
        if (nextScope !== previousScope && this._subscribers > 0) this.fetchAll()
      }
      this._unsubscribeHosts = hosts.$subscribe(refreshScope)
      this._unsubscribeAuth = useAuthStore().$subscribe(refreshScope)
      this._pollInterval = createChangePoller(
        "open_sessions",
        // A read that somebody else began may be older than the change.
        ({ told }) => this.fetchAll({ force: true, told }),
        POLL_INTERVAL_MS,
        { immediate: true },
      )
      this._pollInterval.start()
    },

    stopPolling() {
      this._subscribers = Math.max(0, this._subscribers - 1)
      if (this._subscribers > 0) return

      if (this._pollInterval !== null) {
        this._pollInterval.stop()
        this._pollInterval = null
      }
      if (this._unsubscribeHosts) {
        this._unsubscribeHosts()
        this._unsubscribeHosts = null
      }
      if (this._unsubscribeAuth) {
        this._unsubscribeAuth()
        this._unsubscribeAuth = null
      }
      this._invalidateFetches()
    },
  },
})

readsRunning(() => useConversationsStore().fetchAll({ force: true }))

function mapConversation(data, hostScope) {
  return {
    id: data.id,
    conversation_id: data.conversation_id || data.id,
    runtime_id: data.runtime_id || null,
    saved_name: data.saved_name || null,
    converts: Boolean(data.converts),
    said_first: data.preview || "",
    title: data.title,
    summary: data.summary || "",
    summary_source: data.summary_source || "",
    config_name: data.config_name || data.saved_name || data.id,
    type: data.type,
    status: data.status,
    is_live: Boolean(data.is_live),
    pwd: data.pwd || "",
    node_id: data.node_id || "_host",
    parts: data.parts || [],
    creatures: data.creatures || [],
    last_active: data.last_active || null,
    project: data.project || null,
    also_in: data.also_in || [],
    kept_by: data.kept_by || null,
    called: data.called || {},
    generation: data.generation || null,
    started_by: data.started_by || "",
    turn: data.turn || null,
    waiting: data.waiting || [],
    asks: data.asks || [],
    questions: data.questions || [],
    stop_reason: data.stop_reason || "",
    return_failed: data.return_failed || [],
    stopped_drives: data.stopped_drives || [],
    parts_away: data.parts_away || [],
    last_known: data.last_known || [],
    cut_off: data.cut_off || [],
    pwd_change_pending: Boolean(data.pwd_change_pending),
    pwd_change_error: data.pwd_change_error || null,
    _receivedAt: Date.now(),
    _hostScope: hostScope,
  }
}
