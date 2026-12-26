/**
 * Projects for the sidebar and History: working folders and their nodes,
 * saved sessions fetched on demand, and project edits. Edits
 * show at once and roll back with a message when the server refuses.
 * Project data lives on the server; only which rows are expanded is kept in
 * localStorage.
 */

import { defineStore } from "pinia"
import { ElMessage } from "element-plus"

import { useLocaleStore } from "@/platform/i18n/locale"
import { useInstancesStore } from "@/state/sessions/instances"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useSessionRenameStore } from "@/state/sessions/names/sessionRename"
import { fromSidebar } from "@/state/sessions/sidebarStart"
import { useTabsStore } from "@/state/tabs/tabs"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { projectsAPI, sessionAPI } from "@/platform/api/api"
import { placeOf } from "@/platform/api/placeNode"
import { usePlacesStore } from "@/state/places/places"
import { translate } from "@/platform/i18n/i18n"
import { createChangePoller } from "@/platform/ws/serverChanges/poller"
import { followKinds } from "@/platform/ws/serverChanges/useServerChanged"
import { readLocalJsonPref, writeLocalJsonPref } from "@/platform/prefs/uiPrefs"

const SESSION_PAGE_LIMIT = 500
export const NO_PROJECT = "none"
const POLL_INTERVAL_MS = 30000
const EXPANDED_KEY = "kt.rail.projects.expanded"
const EMPTY_BUCKET = { session_count: 0, running_count: 0, last_active: null }

/** Last segment of a folder path ("" when absent). */
export function folderName(path) {
  const parts = String(path || "")
    .replace(/[\\/]+$/, "")
    .split(/[\\/]/)
  return parts[parts.length - 1] || String(path || "")
}

/** Whether a project lives on a remote worker rather than this server. */
export function isRemoteProject(project) {
  return Boolean(project?.node && project.node !== "_host")
}

export function projectNode(project) {
  return isRemoteProject(project) ? project.node : null
}

function stampOf(project) {
  return `${project.session_count}|${project.running_count}|${project.last_active || ""}`
}

function sessionOrderFrom(data) {
  const order = data?.order
  if (!Array.isArray(order)) return []
  return order.filter(
    (name) =>
      typeof name === "string" &&
      name.length > 0 &&
      (name.length <= 255 || Array.from(name).length <= 255),
  )
}

function say(key, params) {
  const locale = useLocaleStore()
  return translate(locale.locale || locale.current || "en", key, params)
}

function loadExpanded() {
  try {
    const ids = readLocalJsonPref(EXPANDED_KEY, [])
    return Array.isArray(ids) ? ids.filter((id) => typeof id === "string") : []
  } catch {
    return []
  }
}

function saveExpanded(ids) {
  try {
    writeLocalJsonPref(EXPANDED_KEY, ids)
  } catch {
    /* storage unavailable: the rows only forget being open */
  }
}

export const useProjectsStore = defineStore("projects", {
  state: () => ({
    projects: [],
    unassigned: { ...EMPTY_BUCKET },
    includeHidden: false,
    loaded: false,
    loading: false,
    error: "",
    expanded: loadExpanded(),
    sessions: {},
    _generation: 0,
    _inflight: null,
    _scope: null,
    _editing: 0,
    _reordering: null,
    _reorderRefresh: null,
    _sessionOrderWrites: {},
    _sessionMove: null,
    _subscribers: 0,
    _poll: null,
    _unfollow: null,
  }),

  getters: {
    byId: (state) => (id) => state.projects.find((p) => p.id === id) || null,
    isExpanded: (state) => (id) => state.expanded.includes(id),
  },

  actions: {
    /**
     * Read the list; joins a read in flight unless `force`. Old replies are
     * dropped, and an unforced read waits out an edit still being sent.
     * Resolves to `false` when the list was not replaced.
     */
    load({ force = false, retryRename = true } = {}) {
      this._syncScope()
      if (this._sessionMove) return Promise.resolve(false)
      if (this._reordering) {
        if (!force) return Promise.resolve(false)
        if (!this._reorderRefresh) {
          let resolve
          const promise = new Promise((done) => {
            resolve = done
          })
          this._reorderRefresh = { promise, resolve }
        }
        return this._reorderRefresh.promise
      }
      if (!force && this._editing > 0) return Promise.resolve(false)
      if (this._inflight && !force) return this._inflight
      const generation = ++this._generation
      const renameGeneration = useSessionRenameStore().generation
      const scope = this._scope
      this.loading = true
      const includeHidden = this.includeHidden
      const task = Promise.resolve().then(async () => {
        try {
          const ask = () => projectsAPI.list({ includeHidden })
          const begins = !this.loaded && !includeHidden
          const data = await (begins ? fromSidebar("projects", ask) : ask())
          if (generation !== this._generation || scope !== this._scope) return false
          if (renameGeneration !== useSessionRenameStore().generation) {
            if (retryRename) return this.load({ force: true, retryRename: false })
            return false
          }
          this.projects = Array.isArray(data?.projects) ? data.projects : []
          this.unassigned = { ...EMPTY_BUCKET, ...(data?.unassigned || {}) }
          this.loaded = true
          this.error = ""
          this._reconcileSessions()
          if (this.projects.some((p) => placeOf(p.node))) usePlacesStore().learn()
          return true
        } catch (err) {
          if (generation === this._generation) this.error = apiErrorDetail(err)
          return false
        } finally {
          if (this._inflight === task) {
            this._inflight = null
            this.loading = false
          }
        }
      })
      this._inflight = task
      return task
    },

    _syncScope() {
      const scope = getRuntimeScope()
      if (this._scope !== null && this._scope !== scope) {
        this.projects = []
        this.unassigned = { ...EMPTY_BUCKET }
        this.sessions = {}
        this._sessionOrderWrites = {}
        this._sessionMove = null
        this.loaded = false
        this._inflight = null
      }
      this._scope = scope
    },

    /** Keep session lists whose project did not change; reload open ones that did. */
    _reconcileSessions() {
      for (const id of Object.keys(this.sessions)) {
        const project = this.byId(id)
        const entry = this.sessions[id]
        if (!project) {
          delete this.sessions[id]
        } else if (entry.stamp !== stampOf(project)) {
          if (this.isExpanded(id)) void this.loadSessions(id, { force: true })
          else delete this.sessions[id]
        }
      }
    },

    setIncludeHidden(value) {
      this.includeHidden = Boolean(value)
      return this.load({ force: true })
    },

    /** Load all saved sessions of one project. */
    loadSessions(id, { force = false, forMove = false, retryRename = true } = {}) {
      this._syncScope()
      const entry = this.sessions[id]
      if (
        this._sessionMove &&
        (this._sessionMove.sourceId === id ||
          (this._sessionMove.targetId === id && (!forMove || entry?.loaded)))
      )
        return Promise.resolve()
      if (entry && !force && (entry.loaded || entry.pending))
        return entry.pending || Promise.resolve()
      const project = this.byId(id)
      const request = Symbol(id)
      const renameGeneration = useSessionRenameStore().generation
      const scope = this._scope
      const priorOrder = entry?.session_order
      const next = {
        rows: entry?.rows || [],
        session_order: priorOrder,
        loaded: entry?.loaded || false,
        error: "",
        stamp: project ? stampOf(project) : "",
        request,
        pending: null,
      }
      next.pending = (async () => {
        const rows = new Map()
        const fetchPage = (offset) =>
          sessionAPI.list({
            project: id,
            limit: SESSION_PAGE_LIMIT,
            offset,
            sort: "name",
            order: "asc",
          })
        const fetchOrder = async () => {
          const write = this._sessionOrderWrites[id]
          if (write) await write.catch(() => {})
          if (scope !== getRuntimeScope()) return []
          return sessionOrderFrom(await projectsAPI.getSessionOrder(id))
        }
        const readRows = async () => {
          let offset = 0
          while (true) {
            const data = await fetchPage(offset)
            if (scope !== getRuntimeScope() || this.sessions[id]?.request !== request) return
            const page = data?.sessions || []
            for (const row of page) rows.set(row.name, row)
            offset += page.length
            if (page.length < SESSION_PAGE_LIMIT || offset >= data?.total) break
          }
        }
        try {
          const [order, result] = await Promise.allSettled([fetchOrder(), readRows()])
          const current = this.sessions[id]
          if (scope !== getRuntimeScope() || current?.request !== request) return
          if (renameGeneration !== useSessionRenameStore().generation) {
            if (retryRename)
              return this.loadSessions(id, { force: true, forMove, retryRename: false })
            return
          }
          if (current.session_order === priorOrder) {
            current.session_order = order.status === "fulfilled" ? order.value : []
          }
          if (result.status === "rejected") throw result.reason
          current.rows = [...rows.values()]
          current.loaded = true
        } catch (err) {
          const current = this.sessions[id]
          if (
            scope === getRuntimeScope() &&
            current?.request === request &&
            renameGeneration === useSessionRenameStore().generation
          ) {
            const merged = new Map(current.rows.map((row) => [row.name, row]))
            for (const [name, row] of rows) merged.set(name, row)
            current.rows = [...merged.values()]
            current.error = apiErrorDetail(err)
          }
        } finally {
          const current = this.sessions[id]
          if (current && current.request === request) current.pending = null
        }
      })()
      this.sessions[id] = next
      return next.pending
    },

    async setSessionOrder(id, order) {
      this._syncScope()
      if (this._sessionOrderWrites[id]) return false
      const entry = this.sessions[id]
      const scope = this._scope
      const previous = entry?.session_order
      if (entry) entry.session_order = order
      const write = projectsAPI.setSessionOrder(id, order)
      this._sessionOrderWrites[id] = write
      try {
        const data = await write
        if (scope !== getRuntimeScope() || this._sessionOrderWrites[id] !== write) return false
        const current = this.sessions[id]
        if (current) current.session_order = sessionOrderFrom(data)
        return true
      } catch (err) {
        if (scope === getRuntimeScope() && this._sessionOrderWrites[id] === write) {
          const current = this.sessions[id]
          if (current) current.session_order = previous
          ElMessage.error(say("projectDrag.reorderFailed"))
        }
        return false
      } finally {
        if (this._sessionOrderWrites[id] === write) delete this._sessionOrderWrites[id]
      }
    },

    beginSessionMove(sourceId, targetId, row, order) {
      this._syncScope()
      const name = row.session?.name || row.open?.saved_name
      const target = this.byId(targetId)
      const token = Symbol(name)
      const snapshot = {
        scope: this._scope,
        token,
        entries: [sourceId, targetId].map((id) => [id, this.sessions[id]]),
        projects: this.projects.filter((p) => p.id === sourceId || p.id === targetId),
      }
      const session = row.session && {
        ...row.session,
        pwd: target.path,
        node_id: target.node ?? null,
        project: { id: target.id, name: target.name, above: target.above },
      }
      this._sessionMove = { token, sourceId, targetId }
      this._generation++
      this._inflight = null
      this.loading = false
      this.projects = this.projects.map((p) => {
        const delta = p.id === sourceId ? -1 : p.id === targetId ? 1 : 0
        if (!delta) return p
        return {
          ...p,
          session_count: Math.max(0, (p.session_count || 0) + delta),
          ...(row.live ? { running_count: Math.max(0, (p.running_count || 0) + delta) } : {}),
        }
      })
      for (const [id, entry] of snapshot.entries) {
        if (!entry) continue
        this.sessions[id] = {
          ...entry,
          request: null,
          pending: null,
          rows:
            id === sourceId
              ? entry.rows.filter((row) => row.name !== name)
              : session && entry.loaded
                ? [...entry.rows.filter((row) => row.name !== name), session]
                : entry.rows,
          ...(id === targetId && order ? { session_order: order } : {}),
        }
      }
      return snapshot
    },

    finishSessionMove(snapshot, { rollback = false } = {}) {
      this._syncScope()
      if (snapshot.scope !== this._scope || this._sessionMove?.token !== snapshot.token) return
      this._generation++
      this._inflight = null
      this.loading = false
      for (const id of [this._sessionMove.sourceId, this._sessionMove.targetId]) {
        const entry = this.sessions[id]
        if (entry) {
          entry.request = null
          entry.pending = null
        }
      }
      if (rollback) {
        this.projects = this.projects.map(
          (p) => snapshot.projects.find((before) => before.id === p.id) || p,
        )
        for (const [id, entry] of snapshot.entries) {
          if (entry) this.sessions[id] = { ...entry, request: null, pending: null }
          else delete this.sessions[id]
        }
      }
      this._sessionMove = null
    },

    async renameSession(name, title) {
      const scope = getRuntimeScope()
      const renames = useSessionRenameStore()
      ++renames.generation
      const result = await sessionAPI.setTitle(name, title)
      if (scope !== getRuntimeScope()) return false
      title = result?.title ?? title
      ++renames.generation
      for (const row of useConversationsStore().rows) {
        if (row.saved_name !== name) continue
        row.title = title
        if (title && row.is_live && row.runtime_id) {
          useInstancesStore().renameSession(row.runtime_id, title)
        }
      }
      useTabsStore().renameSavedViewer(name, title)
      renames.completed = { name, title }
      for (const entry of Object.values(this.sessions)) {
        entry.rows = entry.rows.map((row) => (row.name === name ? { ...row, title } : row))
      }
      return true
    },

    removeCachedSession(id, name) {
      const entry = this.sessions[id]
      if (!entry) return
      if (!entry.loaded) return this.invalidateSessions(id)
      entry.request = null
      entry.pending = null
      entry.rows = entry.rows.filter((row) => row.name !== name)
    },

    /** Drop cached session lists: one project's, or all when `id` is omitted. */
    invalidateSessions(id = null) {
      const held = (key) =>
        this._sessionMove &&
        (this._sessionMove.sourceId === key || this._sessionMove.targetId === key)
      if (id === null) {
        for (const key of Object.keys(this.sessions)) if (!held(key)) delete this.sessions[key]
      } else if (!held(id)) delete this.sessions[id]
    },

    toggleExpanded(id) {
      const open = this.isExpanded(id)
      this.expanded = open ? this.expanded.filter((x) => x !== id) : [...this.expanded, id]
      saveExpanded(this.expanded)
      if (!open) return this.loadSessions(id)
      return Promise.resolve()
    },

    /** Adopt a folder. Returns the new project, or null after telling the user why not. */
    async add(path, { node = null, name = null } = {}) {
      if (this._reordering) {
        const scope = getRuntimeScope()
        while (this._reordering) await this._reordering
        if (getRuntimeScope() !== scope) return null
      }
      this._editing++
      try {
        const project = await projectsAPI.add({ path, node, name })
        this._generation++
        const rest = this.projects.filter((p) => p.id !== project.id)
        const index = project.pinned ? 0 : rest.findIndex((p) => !p.pinned)
        rest.splice(index < 0 ? rest.length : index, 0, project)
        this.projects = rest
        this.invalidateSessions()
        await this.load({ force: true })
        return project
      } catch (err) {
        ElMessage.error(say("lab.rail.projects.addFailed", { message: apiErrorDetail(err) }))
        return null
      } finally {
        this._editing--
      }
    },

    async reorder(sourceId, targetId, placement) {
      this._syncScope()
      const source = this.byId(sourceId)
      const target = this.byId(targetId)
      if (this._editing || this._reordering || !source || !target || sourceId === targetId)
        return false
      const node = projectNode(source)
      const pinned = Boolean(source.pinned)
      const sameGroup = (p) => projectNode(p) === node && Boolean(p.pinned) === pinned
      if (!sameGroup(target)) return false

      const before = this.projects
      const group = before.filter(sameGroup)
      group.splice(group.indexOf(source), 1)
      const to = group.indexOf(target) + Number(placement === "after")
      group.splice(to, 0, source)
      let index = 0
      const scope = this._scope
      const includeHidden = this.includeHidden
      this._generation++
      let finishReorder
      this._reordering = new Promise((resolve) => {
        finishReorder = resolve
      })
      this.projects = before.map((p) => (sameGroup(p) ? group[index++] : p))
      try {
        const order = group.map(({ id, path, node }) => ({ id, path, node: node ?? null }))
        const data = await projectsAPI.reorder({ order, node, pinned, includeHidden })
        this._syncScope()
        if (this._scope !== scope || this.includeHidden !== includeHidden) return false
        this.projects = data.projects
        this.unassigned = { ...EMPTY_BUCKET, ...(data.unassigned || {}) }
        this._reconcileSessions()
        return true
      } catch (err) {
        this._syncScope()
        if (this._scope === scope) {
          this.projects = before
          ElMessage.error(say("projectDrag.reorderFailed"))
        }
        return false
      } finally {
        this._reordering = null
        finishReorder()
        const refresh = this._reorderRefresh
        this._reorderRefresh = null
        if (refresh || this._scope !== scope || this.includeHidden !== includeHidden) {
          const load = this.load({ force: true })
          refresh?.resolve(load)
        }
      }
    },

    rename(id, name) {
      const clean = typeof name === "string" && name.trim() ? name.trim() : null
      return this._edit(id, { name: clean }, (p) => ({ ...p, name: clean ?? folderName(p.path) }))
    },

    setPinned(id, pinned) {
      return this._edit(id, { pinned: Boolean(pinned) }, (p) => ({ ...p, pinned: Boolean(pinned) }))
    },

    hide(id) {
      return this._edit(id, { hidden: true }, (p) => ({ ...p, hidden: true }))
    },

    unhide(id) {
      return this._edit(id, { hidden: false }, (p) => ({ ...p, hidden: false }))
    },

    /** Forget what was saved about a project; the server may list it again from history. */
    async forget(id) {
      if (this._reordering) {
        const scope = getRuntimeScope()
        while (this._reordering) await this._reordering
        if (getRuntimeScope() !== scope) return false
      }
      const index = this.projects.findIndex((p) => p.id === id)
      if (index < 0) return false
      const before = this.projects[index]
      this._generation++
      this._editing++
      this.projects = this.projects.filter((p) => p.id !== id)
      try {
        await projectsAPI.forget(id)
      } catch (err) {
        this._editing--
        this._restore(before, index)
        ElMessage.error(say("lab.rail.projects.editFailed", { message: apiErrorDetail(err) }))
        return false
      }
      this._editing--
      this.invalidateSessions()
      await this.load({ force: true })
      return true
    },

    /** Show an edit at once, send it, then take the server's row; restore it on refusal. */
    async _edit(id, patch, apply) {
      if (this._reordering) {
        const scope = getRuntimeScope()
        while (this._reordering) await this._reordering
        if (getRuntimeScope() !== scope) return false
      }
      const index = this.projects.findIndex((p) => p.id === id)
      if (index < 0) return false
      const before = this.projects[index]
      const after = apply(before)
      this._generation++
      this._editing++
      this.projects = this._place(after, index)
      let saved
      try {
        saved = await projectsAPI.update(id, patch)
      } catch (err) {
        this._editing--
        this._restore(before, index)
        ElMessage.error(say("lab.rail.projects.editFailed", { message: apiErrorDetail(err) }))
        return false
      }
      this._editing--
      const at = this.projects.findIndex((p) => p.id === id)
      if (saved?.id && at >= 0) this.projects = this._place(saved, at)
      if ("hidden" in patch) this.invalidateSessions(id)
      await this.load({ force: true })
      return true
    },

    /** Put a pin change at the boundary without disturbing either group's order. */
    _place(project, index) {
      const list = [...this.projects]
      if (project.hidden && !this.includeHidden) {
        list.splice(index, 1)
        return list
      }
      const pinChanged = Boolean(list[index].pinned) !== Boolean(project.pinned)
      if (!pinChanged) {
        list[index] = project
      } else {
        list.splice(index, 1)
        const boundary = project.pinned ? 0 : list.findIndex((p) => !p.pinned)
        list.splice(boundary < 0 ? list.length : boundary, 0, project)
      }
      return list
    },

    _restore(project, index) {
      this._generation++
      const list = this.projects.filter((p) => p.id !== project.id)
      list.splice(Math.min(index, list.length), 0, project)
      this.projects = list
    },

    /** Sessions are called otherwise, are new or gone: read those of the open projects again. */
    readSessionsAgain() {
      for (const id of Object.keys(this.sessions)) {
        if (this.isExpanded(id)) void this.loadSessions(id, { force: true })
        else this.invalidateSessions(id)
      }
    },

    /** Keep the list current while a sidebar shows it; counted per caller. */
    startPolling() {
      this._subscribers++
      if (this._poll) return
      this._poll = createChangePoller("projects", () => this.load(), POLL_INTERVAL_MS, {
        immediate: true,
      })
      this._poll.start()
      this._unfollow = followKinds(["saved_sessions"], () => this.readSessionsAgain())
    },

    stopPolling() {
      this._subscribers = Math.max(0, this._subscribers - 1)
      if (this._subscribers > 0 || !this._poll) return
      this._poll.stop()
      this._poll = null
      this._unfollow()
      this._unfollow = null
    },
  },
})
