/**
 * Session-detail store — owns the active session being browsed in the
 * Session Viewer. Loads ``meta`` (via the existing history-index
 * endpoint), ``tree`` (V1) and ``summary`` (V1) on demand.
 *
 * Tab state lives here too so deep-linking via ``?tab=trace`` survives
 * a refresh and switching tabs doesn't refetch the tree / summary.
 *
 * **Per-scope** (scope = session name). Two macro-shell session-viewer
 * tabs for different saved sessions each get their own bucket and
 * don't trample each other's tab state / loaded meta. Outside a
 * provider (v1 page route) the default-scope store keeps the
 * historical singleton behaviour.
 */

import { defineStore } from "pinia"
import { getCurrentInstance } from "vue"

import { injectScope, disposeScopeStore, registerScopeDisposer } from "@/platform/scope/useScope"
import { sessionAPI } from "@/platform/api/api"
import { readOn } from "@/state/sessions/saved/followed"
import { besideRuns } from "@/state/sessions/saved/besideRuns"
import { originNode, sessionStatus } from "@/state/sessions/saved/historyRows"
import { useSessionRenameStore } from "@/state/sessions/names/sessionRename"

const VALID_TABS = new Set(["overview", "trace", "conv", "cost", "find", "diff", "drives"])
const summaryRequests = new WeakMap()
let nextRequestId = 0
// So long the parts that change seldom, or that no open tab shows, are left as they are.
const SELDOM_MS = 10000
const validTab = (tab) => (VALID_TABS.has(tab) ? tab : "overview")

function agentNames(names) {
  return [
    ...new Set(names.filter((name) => typeof name === "string" && name && !name.startsWith("ch:"))),
  ]
}

function requestIdentity(store, counter) {
  const name = store.name
  const binding = store.bindingGeneration
  const epoch = store.loadEpoch
  const request = ++nextRequestId
  store[counter] = request
  return () =>
    store.name === name &&
    store.bindingGeneration === binding &&
    store.loadEpoch === epoch &&
    store[counter] === request
}

const _sessionDetailOptions = {
  state: () => ({
    name: "",
    activeTab: "overview",
    meta: null,
    /** The title of the session as the lists have it, "" without one. */
    title: "",
    /** The one-line summary the session is listed with, "" without one. */
    summaryLine: "",
    // What was said first in a session without a name and a summary.
    firstSaid: "",
    targets: [],
    /** The parts of a team on several machines, `{name, node_id, agents, state}`. */
    parts: [],
    /** The name behind each creature id of the session, also of those that left it. */
    names: {},
    /** How the list says it stands: `running`, `away`, … or "" (see `sessionStatus`). */
    standing: "",
    /** The machine it last ran on, "" for this computer. */
    origin: "",
    viewerAgents: [],
    /** Whose trace was asked for from outside the Trace tab, "" when nobody's was. */
    traceOf: "",
    unfilteredSummary: null,
    tree: null,
    summary: null,
    bindingGeneration: 0,
    loadEpoch: 0,
    metaRequest: 0,
    treeRequest: 0,
    summaryRequest: 0,
    discoveryRequest: 0,
    metaStatus: "idle",
    summaryStatus: "idle",
    summaryAgents: [],
    summaryError: "",
    loadingMeta: false,
    loadingTree: false,
    loadingSummary: false,
    error: "",
    // True when the bound session is LIVE (the inspector embeds the
    // viewer for a running graph): the Drives tab then reads the live
    // ``/sessions/{sid}/drives`` route, whose offline saved counterpart
    // returns [] under the live writer lock (UXI-01). Saved viewers keep
    // it false and read the persisted sidecar.
    live: false,
    // Whether a live session still runs, as the list of the running ones has it.
    runs: true,
    // When a running session was last read whole, see ``refresh``.
    wholeAt: 0,
    /** Whether the last reading failed; what is on the screen is then of an earlier one. */
    behind: false,
    /** How often a part of the page could not be read, see ``missed``. */
    misses: 0,
  }),

  getters: {
    // Enumerate EVERY creature in the graph, not just the root. The
    // no-agent ``/summary`` lists all creatures (+ attached namespaces)
    // and the history-index ``targets`` are the exact source the
    // conversation dropdown uses; union both (summary first for the
    // viewer-default ordering) and fall back to ``meta.agents`` before
    // either has loaded (UXI-03). Channel targets (``ch:``) are excluded.
    agents: (state) => {
      const names = []
      const seen = new Set()
      const add = (n) => {
        if (typeof n === "string" && n && !n.startsWith("ch:") && !seen.has(n)) {
          seen.add(n)
          names.push(n)
        }
      }
      for (const n of state.summaryAgents) add(n)
      for (const n of state.viewerAgents) add(n)
      for (const n of (state.summary && state.summary.agents) || []) add(n)
      for (const n of state.targets || []) add(n)
      for (const n of (state.meta && state.meta.agents) || []) add(n)
      return names
    },
    /** What agents of plugins did beside the creatures, see `besideRuns`. */
    beside: (state) => besideRuns(state.tree),
    /** What the reader sees for a creature of the session: its name, numbered when several had it. */
    labelOf() {
      const labels = new Map()
      const times = new Map()
      for (const agent of this.agents) {
        const name = this.names[agent] || agent
        const time = (times.get(name) || 0) + 1
        times.set(name, time)
        labels.set(agent, time > 1 ? `${name} (${time})` : name)
      }
      for (const run of this.beside) labels.set(run.id, run.label)
      return (agent) => labels.get(agent) || this.names[agent] || agent
    },
    /** Whether it runs and its record is not there yet. */
    begins: (state) =>
      state.live && state.runs && [state.metaStatus, state.summaryStatus].includes("not-found"),
    traceDiscovery(state) {
      if (["idle", "pending"].includes(state.summaryStatus)) return { status: "pending", agent: "" }
      const summaryAgent = state.summaryAgents[0]
      if (state.summaryStatus === "success" && summaryAgent)
        return { status: "ready", agent: summaryAgent }
      if (["idle", "pending"].includes(state.metaStatus)) return { status: "pending", agent: "" }
      const candidates =
        state.metaStatus === "success"
          ? agentNames([...state.targets, ...(state.meta?.agents || [])])
          : []
      const preferred = state.meta?.viewer_default_agent
      const agent = candidates.includes(preferred) ? preferred : candidates[0]
      if (agent) return { status: "ready", agent }
      const error = state.summaryError || state.error
      if (error) return { status: "error", agent: "", error }
      return { status: this.begins ? "pending" : "empty", agent: "", error }
    },
    needsSummary: (state) => state.live || state.activeTab !== "conv",
    primaryAgent() {
      return this.agents[0] || null
    },
    formatVersion: (state) => state.meta && state.meta.format_version,
    isMigrated: (state) => state.meta && state.meta.format_version === 1,
  },

  actions: {
    setTab(tab) {
      this.activeTab = validTab(tab)
      if (!this.name) return
      if (this.live && this.summaryStatus === "success") return this.refresh()
      if (this.needsSummary) return this.ensureSummary()
    },

    /** Open the Trace tab on `agent`, a creature or an agent beside one. */
    showTrace(agent) {
      this.traceOf = agent
      return this.setTab("trace")
    },

    ensureSummary() {
      if (!this.name) return Promise.resolve()
      if (this.summaryStatus === "success") {
        requestIdentity(this, "summaryRequest")
        this.summary = this.unfilteredSummary
        this.loadingSummary = false
        return Promise.resolve()
      }
      const pending = summaryRequests.get(this)
      if (pending?.epoch === this.loadEpoch && pending.name === this.name) {
        const current = requestIdentity(this, "summaryRequest")
        return pending.promise.then(() => {
          if (!current()) return
          this.summary = this.summaryStatus === "success" ? this.unfilteredSummary : null
          this.loadingSummary = false
        })
      }
      return this.loadSummary()
    },

    /** Load everything anew, for who tries again after a failure. */
    requestReload() {
      if (this.name) this.load(this.name)
    },

    /** A part of the page could not be read; a running session is read again. */
    missed() {
      this.misses += 1
      this.behind = true
    },

    /**
     * Read on in a running session: the head of the page and what the open tab shows, in
     * place. ``whole`` reads the numbers and the tree too, which else wait their turn when no
     * open tab shows them. What could not be loaded before is loaded. False when something
     * could not be read; all that is shown stays.
     */
    async refresh(options) {
      if (!this.name) return true
      if ([this.metaStatus, this.summaryStatus].includes("pending")) return true
      const { misses } = this
      const all = await this._readAll(options)
      this.behind = !all || misses !== this.misses
      return !this.behind
    },

    async _readAll({ whole = false } = {}) {
      if (this.metaStatus !== "success" || this.summaryStatus !== "success") {
        await this.load(this.name)
        const read = this.metaStatus === "success" && this.summaryStatus === "success"
        const ended = !this.runs && this.metaStatus === "not-found"
        return ended || ((await readOn(this)) && read)
      }
      const before = this.targets.join()
      const head = await this._readMeta()
      if (head === "ended") return true
      const seldom =
        whole || before !== this.targets.join() || Date.now() - this.wholeAt >= SELDOM_MS
      if (seldom) this.wholeAt = Date.now()
      const parts = [readOn(this)]
      if (seldom || ["overview", "cost"].includes(this.activeTab)) parts.push(this._readSummary())
      if (seldom) parts.push(this._readTree())
      return (await Promise.all(parts)).every(Boolean) && head
    },

    /** Whether the head could be read; "ended" once nothing runs under this name any more. */
    async _readMeta() {
      const { name } = this
      const current = requestIdentity(this, "metaRequest")
      const renames = useSessionRenameStore().generation
      let ended = false
      const data = await sessionAPI.getHistoryIndex(name).catch((err) => {
        ended = err?.response?.status === 404
        return null
      })
      if (ended) return "ended"
      if (data && current() && renames === useSessionRenameStore().generation) this._setMeta(data)
      return Boolean(data)
    },

    async _readSummary() {
      const current = requestIdentity(this, "summaryRequest")
      const data = await sessionAPI.getSummary(this.name).catch(() => null)
      if (!data || !current()) return Boolean(data)
      this.summary = this.unfilteredSummary = data
      this.summaryAgents = agentNames(data.agents || [])
      return true
    },

    async _readTree() {
      const current = requestIdentity(this, "treeRequest")
      const data = await sessionAPI.getTree(this.name).catch(() => null)
      if (data && current()) this.tree = data
      return Boolean(data)
    },

    async load(name, { tab = this.activeTab } = {}) {
      if (!name) return
      this.activeTab = validTab(tab)
      summaryRequests.delete(this)
      const isSwitch = name !== this.name
      this.name = name
      this.loadEpoch++
      this.wholeAt = Date.now()
      this.metaStatus = "idle"
      this.summaryStatus = "idle"
      this.unfilteredSummary = null
      this.loadingSummary = false
      this.summaryAgents = []
      this.summaryError = ""
      if (isSwitch) {
        this.bindingGeneration++
        this.meta = null
        this.targets = []
        this.parts = []
        this.names = {}
        this.standing = ""
        this.origin = ""
        this.viewerAgents = []
        this.traceOf = ""
        this.tree = null
        this.summary = null
        this.error = ""
      }
      const requests = [this.loadMeta(), this.loadTree()]
      if (this.needsSummary) requests.push(this.ensureSummary())
      else this.summary = null
      await Promise.all(requests)
    },

    async loadMeta() {
      if (!this.name) return
      const name = this.name
      const current = requestIdentity(this, "metaRequest")
      const renameGeneration = useSessionRenameStore().generation
      this.loadingMeta = true
      this.metaStatus = "pending"
      this.error = ""
      try {
        const data = await sessionAPI.getHistoryIndex(name)
        if (!current()) return
        if (renameGeneration !== useSessionRenameStore().generation) return this.loadMeta()
        this._setMeta(data)
        this.metaStatus = "success"
      } catch (err) {
        if (!current()) return
        if (renameGeneration !== useSessionRenameStore().generation) return this.loadMeta()
        this.metaStatus = err?.response?.status === 404 ? "not-found" : "error"
        if (this.live) this.missed()
        // A just-started / unpersisted live session has no saved index
        // yet — a 404 is a benign empty state, not a load failure.
        if (err?.response?.status === 404 && this.live) return
        if (err?.response?.status === 404) {
          this.meta = null
          this.standing = ""
          this.targets = []
          this.viewerAgents = []
        } else {
          this.error = `Failed to load session metadata: ${err.message || err}`
        }
      } finally {
        if (current()) this.loadingMeta = false
      }
    },

    _setMeta(data) {
      this.meta = data.converts ? { ...data.meta, converts: true } : data.meta || null
      this.title = data.title || ""
      this.summaryLine = data.summary || ""
      this.firstSaid = data.preview || ""
      this.targets = data.targets || []
      this.parts = data.parts || []
      this.names = data.names || {}
      this.standing = sessionStatus(data)
      this.origin = originNode(data.meta)
      this.viewerAgents = agentNames(data.viewer_agents || [])
    },

    async loadTree() {
      if (!this.name) return
      const name = this.name
      const current = requestIdentity(this, "treeRequest")
      this.loadingTree = true
      try {
        const data = await sessionAPI.getTree(name)
        if (current()) this.tree = data
      } catch (err) {
        if (!current()) return
        console.warn("Failed to load session tree:", err)
        this.tree = null
      } finally {
        if (current()) this.loadingTree = false
      }
    },

    loadSummary(agent = null) {
      if (!this.name) return Promise.resolve()
      const promise = this.fetchSummary(agent)
      if (agent == null) {
        const request = { name: this.name, epoch: this.loadEpoch, promise }
        summaryRequests.set(this, request)
        promise.finally(() => {
          if (summaryRequests.get(this) === request) summaryRequests.delete(this)
        })
      }
      return promise
    },

    async fetchSummary(agent) {
      if (!this.name) return
      const name = this.name
      const current = requestIdentity(this, "summaryRequest")
      const discoveryCurrent =
        agent == null ? requestIdentity(this, "discoveryRequest") : () => false
      if (agent == null) {
        this.summaryStatus = "pending"
        this.summaryAgents = []
        this.summaryError = ""
      }
      this.loadingSummary = true
      try {
        const data = await sessionAPI.getSummary(name, agent)
        if (current()) this.summary = data
        if (discoveryCurrent()) {
          this.unfilteredSummary = data
          this.summaryAgents = agentNames(data?.agents || [])
          this.summaryStatus = "success"
        }
      } catch (err) {
        if (current()) {
          console.warn("Failed to load session summary:", err)
          if (!this.live) this.summary = null
        }
        if (discoveryCurrent()) {
          if (this.live) this.missed()
          this.summaryStatus = err?.response?.status === 404 ? "not-found" : "error"
          this.summaryError =
            this.summaryStatus === "error"
              ? `Failed to load session summary: ${err.message || err}`
              : ""
        }
      } finally {
        if (current()) this.loadingSummary = false
      }
    },
  },
}

const _sessionDetailFactories = new Map()

function _factoryFor(scope) {
  const key = scope || "default"
  let useFn = _sessionDetailFactories.get(key)
  if (!useFn) {
    useFn = defineStore(`sessionDetail:${key}`, _sessionDetailOptions)
    _sessionDetailFactories.set(key, useFn)
    if (scope) {
      registerScopeDisposer(scope, (pinia) => {
        try {
          const store = useFn(pinia)
          store.loadEpoch++
          summaryRequests.delete(store)
          disposeScopeStore(store, pinia)
        } catch {
          /* swallow */
        }
        _sessionDetailFactories.delete(key)
      })
    }
  }
  return useFn
}

export function useSessionDetailStore(scope) {
  if (scope !== undefined) return _factoryFor(scope)()
  if (getCurrentInstance()) return _factoryFor(injectScope())()
  return _factoryFor(null)()
}
