/**
 * Cluster store — single owner of lab-host cluster state.
 *
 * Modes:
 *   - "standalone": no other machine may join.  ``isCluster`` is false
 *                   unless one that did is away.
 *   - "lab-host"  : at least the host is connected.  ``sites`` lists
 *                   this server and every connected worker.
 *
 * Hydration:
 *   - ``hydrate()`` reads the mode and who is away from ``GET /api/lab/status``,
 *     and the site inventory from ``GET /api/nodes``, which is 404 while no
 *     machine may join and none is away.
 *   - ``follow()`` does so again whenever the user lets machines join or not
 *     any more, while the server runs.
 *
 * Machines that are not there:
 *   - ``away`` lists the ones that were connected and left, with the ids
 *     of their sessions, those whose creatures were ``removed`` and its
 *     other ``creatures`` with what it does to each once it is back,
 *     and ``stopping`` for sessions that stop or end as a whole then
 *     (``GET /api/lab/status``); it is read again
 *     whenever the running sessions change.
 *   - ``returning`` lists connected ones whose sessions are still being
 *     started again there.
 *   - ``goingOn`` has the ids of teams that run on while the machine of
 *     their first part, which has the same id, is away or brings it back.
 *   - ``disconnected`` has when the user disconnected a machine, in ms: it stays off. Such a
 *     one in ``away`` has it as ``disconnectedAt``.
 *   - ``unlisted`` names those the user took off the list of machines; ``listed`` are the
 *     others of ``away``.
 *   - ``older`` names the connected ones that are too old to stay off.
 *   - ``newer`` names the ones that cannot join until this server is updated.
 *   - ``silent`` names the ones that are connected and do not answer.
 *   - ``clocks`` has by how many seconds the clock of a connected one is ahead of the
 *     server's, negative for behind.
 *
 * Polling:
 *   - 15 s by default.  Each poll fans out N RPCs on the backend
 *     (one ``list_creatures`` per worker for creature counts), so
 *     faster polling is expensive at cluster size.
 *
 * Terminology:
 *   - Wire format: ``node_id``.  We KEEP that field name on
 *     ``cluster.sites[*].nodeId`` so callers can copy field
 *     references between the network layer and the store.
 *   - User-visible copy says "host" / "worker" / "site".  Never
 *     "node" (that's a graph node — different concept).
 *   - Component code references sites by ``siteId`` locally.
 */

import { defineStore } from "pinia"
import { computed, ref, watch } from "vue"

import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { nodesAPI } from "@/platform/api/api"
import { placeLabel, placeOf } from "@/platform/api/placeNode"
import { watchKind } from "@/platform/ws/serverChanges/feed"
import { createChangePoller } from "@/platform/ws/serverChanges/poller"

const POLL_INTERVAL_MS = 15_000
const HOST_SITE_ID = "_host"
// The longest a session is still shown as waiting for a machine that is back.
const BACK_WITHIN_MS = 2_000

let readRunning = async () => {}
/** Set what reads the sessions that run: they are known before their machine is said to be back. */
export function readsRunning(read) {
  readRunning = read
}

/** Whether a machine in `before` has a session that none in `after` waits for. */
function anyBack(before, after) {
  const waiting = new Set(after.flatMap((machine) => machine.sessions || []))
  return before.some((machine) => machine.sessions.some((id) => !waiting.has(id)))
}

/**
 * Deterministic color hash for a site id.  Returns one of a fixed
 * palette so the same ``worker-1`` is the same color across the UI.
 * The host always renders as ``neutral`` — never gets a color.
 * A place has the color of its name, whichever machine works there.
 */
const SITE_PALETTE = ["teal", "amber", "iolite", "rose", "violet", "cyan", "lime"]
export function siteColorFor(nodeId) {
  if (!nodeId || nodeId === HOST_SITE_ID) return "neutral"
  const named = placeLabel(nodeId) || nodeId
  let hash = 0
  for (let i = 0; i < named.length; i++) {
    hash = (hash * 31 + named.charCodeAt(i)) & 0xffffffff
  }
  return SITE_PALETTE[Math.abs(hash) % SITE_PALETTE.length]
}

export const useClusterStore = defineStore("cluster", () => {
  /** @type {import('vue').Ref<"standalone"|"lab-host">} */
  const mode = ref("standalone")
  /** @type {import('vue').Ref<Array<{nodeId: string, isHost: boolean, status: string, creatures: number|null}>>} */
  const sites = ref([])
  const error = ref("")
  const lastHydratedAt = ref(0)
  /** @type {import('vue').Ref<Array<{nodeId: string, since: number|null, sessions: string[], removed: string[], creatures: Record<string, string>|null, stopping: Record<string, string>}>>} */
  const away = ref([])
  /** Connected machines with sessions that are still being started there again.
   *  @type {import('vue').Ref<Array<{nodeId: string, sessions: string[]}>>} */
  const returning = ref([])
  /** @type {import('vue').Ref<string[]>} */
  const goingOn = ref([])
  /** Ids of the connected machines as the lab status says, or null before the first answer. */
  const connected = ref(null)
  const newer = ref([])
  /** @type {import('vue').Ref<Record<string, number>>} */
  const disconnected = ref({})
  const unlisted = ref([])
  const older = ref([])
  const silent = ref([])
  const clocks = ref({})

  let interval = null
  let stopWatching = null
  let statusRequest = 0
  // The request whose answer is kept.
  let statusKept = 0

  /** Whether other machines may join, or one that did is away. */
  const isCluster = computed(() => mode.value === "lab-host" || away.value.length > 0)
  const siteCount = computed(() => sites.value.length)
  // Pickers only appear when there's a real choice to make.
  const showPickers = computed(() => isCluster.value && siteCount.value >= 2)
  const siteById = computed(() => Object.fromEntries(sites.value.map((s) => [s.nodeId, s])))
  const hostSite = computed(() => sites.value.find((s) => s.isHost) || null)
  const workerSites = computed(() => sites.value.filter((s) => !s.isHost))

  const listed = computed(() => away.value.filter(({ nodeId }) => !unlisted.value.includes(nodeId)))

  /** Changes whenever a machine leaves, comes back, or loses a session to another one. */
  const awayKey = computed(() =>
    [
      ...away.value.map(({ nodeId, disconnectedAt, sessions, creatures, stopping }) => [
        nodeId,
        disconnectedAt || "",
        ...sessions,
        ...Object.entries({ ...creatures, ...stopping }).flat(),
      ]),
      ...returning.value.map(({ nodeId, sessions }) => ["returning", nodeId, ...sessions]),
      ["goingOn", ...goingOn.value],
    ]
      .map((words) => words.join(" "))
      .join("|"),
  )

  /**
   * The machine a session waits for: `{nodeId, since}`, or null when it is
   * there or its team goes on without it. `home` is the machine the session is
   * known to live on; it counts as away when it is not connected, `since` null
   * when the lab has no record.
   * `returning` is true when it is there and starts the session again, `formerEnds` while the
   * KT before this one has not closed it yet.
   */
  function awayOf(sessionId, home = "") {
    if (!isCluster.value || goingOn.value.includes(sessionId)) return null
    const listed = away.value.find((machine) => machine.sessions.includes(sessionId))
    if (listed) return listed
    if (isRemoved(sessionId)) return null
    const back = returning.value.find((machine) => machine.sessions.includes(sessionId))
    if (back) return { nodeId: back.nodeId, since: null, returning: true }
    if (!home || home === HOST_SITE_ID || !connected.value || connected.value.includes(home))
      return null
    return away.value.find((machine) => machine.nodeId === home) || { nodeId: home, since: null }
  }

  /** Whether a machine can be asked now, as far as the lab status says; for a place, the one that reaches it. */
  function isThere(node) {
    const nodeId = placeOf(node)?.home || node
    if (!nodeId || nodeId === HOST_SITE_ID || !connected.value) return true
    return connected.value.includes(nodeId)
  }

  /** What an open conversation that does not run waits for, as `awayOf` tells it, or null. */
  function waitsFor(row) {
    if (row.is_live) return null
    const machine = awayOf(row.saved_name)
    if (machine || isRemoved(row.saved_name)) return machine
    const waiting = { nodeId: row.node_id || HOST_SITE_ID, since: null }
    if (row.stop_reason === "coming")
      return { ...waiting, returning: true, formerEnds: Boolean(row.former_ends) }
    return row.stop_reason === "away" ? awayOf(row.saved_name, row.node_id) || waiting : null
  }

  /** Whether every creature of the session was removed while its machine is away. */
  function isRemoved(sessionId) {
    if (goingOn.value.includes(sessionId)) return false
    return away.value.some((machine) => machine.removed?.includes(sessionId))
  }

  /** What a session does once its machine is back: "stop_session", "end_session" or "". */
  function stoppingOf(sessionId) {
    const machine = away.value.find((one) => one.stopping?.[sessionId])
    return machine?.stopping[sessionId] || ""
  }

  function isSilent(nodeId) {
    return silent.value.includes(nodeId)
  }

  function setSilent(nodeIds) {
    silent.value = isCluster.value ? nodeIds : []
  }

  /** The lab's status; once it is told, its answer is kept here, or that of a later request. */
  async function askStatus() {
    const mine = ++statusRequest
    const scope = getRuntimeScope()
    const status = await nodesAPI.labStatus()
    const isNewer = () => mine > statusKept && scope === getRuntimeScope()
    if (!isNewer()) return status
    const here = (status?.clients || []).map((client) => client.node_id)
    const gone = (status?.away || []).filter((machine) => !here.includes(machine.node_id))
    const waiting = [...gone, ...(status?.returning || [])]
    if (anyBack([...away.value, ...returning.value], waiting)) {
      await Promise.race([readRunning(), new Promise((done) => setTimeout(done, BACK_WITHIN_MS))])
      if (!isNewer()) return status
    }
    statusKept = mine
    if (status?.mode) mode.value = status.mode
    connected.value = here
    clocks.value = Object.fromEntries(
      (status?.clients || []).map((client) => [client.node_id, client.clock_ahead || 0]),
    )
    newer.value = (status?.newer || [])
      .map((machine) => machine.node_id)
      .filter((nodeId) => !connected.value.includes(nodeId))
    disconnected.value = Object.fromEntries(
      (status?.disconnected || []).map((machine) => [machine.node_id, machine.at * 1000]),
    )
    unlisted.value = status?.unlisted || []
    older.value = (status?.clients || [])
      .filter((client) => client.stays_off === false)
      .map((client) => client.node_id)
    away.value = gone.map((machine) => ({
      nodeId: machine.node_id,
      disconnectedAt: disconnected.value[machine.node_id] || null,
      since: machine.last_seen ? machine.last_seen * 1000 : null,
      sessions: machine.sessions || [],
      removed: machine.removed || [],
      creatures: machine.creatures || null,
      stopping: machine.stopping || {},
    }))
    returning.value = (status?.returning || []).map((machine) => ({
      nodeId: machine.node_id,
      sessions: machine.sessions || [],
    }))
    goingOn.value = status?.going_on || []
    return status
  }

  /** Ask which machines are connected and which are away. Keeps the last answer on a failure. */
  const refreshAway = () => askStatus().catch(() => {})

  /** Whether `sites` has just the machines that are connected as the lab status says. */
  function sitesFit() {
    if (!connected.value) return true
    const listed = workerSites.value.map((site) => site.nodeId)
    return [...listed].sort().join("\n") === [...connected.value].sort().join("\n")
  }

  /** As `refreshAway`; the site inventory is read too when a machine came or left since. */
  async function refreshMachines() {
    await refreshAway()
    if (!sitesFit()) interval?.changed()
  }

  function forgetAway() {
    statusKept = statusRequest
    away.value = []
    returning.value = []
    goingOn.value = []
    connected.value = null
    newer.value = []
    disconnected.value = {}
    unlisted.value = []
    older.value = []
    silent.value = []
    clocks.value = {}
  }

  function colorFor(nodeId) {
    return siteColorFor(nodeId)
  }

  /** Look up a site by id, or null. */
  function getSite(nodeId) {
    return siteById.value[nodeId] || null
  }

  /** No other machine can connect here. */
  function alone() {
    mode.value = "standalone"
    sites.value = []
    forgetAway()
    lastHydratedAt.value = Date.now()
  }

  /** Read the machines; resolves to `false` when the server gave no answer. */
  async function hydrate() {
    error.value = ""
    let known = null
    let resp
    try {
      if (isCluster.value) {
        // The status is a cheap answer; the node list waits for silent machines.
        known = refreshAway()
      } else {
        await askStatus()
        if (!isCluster.value) return alone()
      }
      resp = await nodesAPI.list()
    } catch (e) {
      // Without a lab there is no node list any more.
      if (e?.response?.status === 404) return alone()
      // Other failures (5xx / network): leave previous mode + sites
      // in place so a transient hiccup doesn't flap the UI.
      error.value = e?.message || String(e)
      lastHydratedAt.value = Date.now()
      return false
    }
    sites.value = (resp?.nodes || []).map((n) => ({
      nodeId: n.node_id,
      isHost: !!n.is_host,
      status: n.status || "unknown",
      creatures: typeof n.creatures === "number" ? n.creatures : null,
    }))
    silent.value = sites.value
      .filter((site) => site.status === "unreachable")
      .map((site) => site.nodeId)
    await known
    lastHydratedAt.value = Date.now()
  }

  function startPolling() {
    if (interval) return
    stopWatching = watchKind("active_sessions", {
      watching: () => {},
      changed: refreshMachines,
      down: () => {},
    })
    interval = createChangePoller("nodes", hydrate, POLL_INTERVAL_MS)
    interval.start()
  }

  function stopPolling() {
    if (!interval) return
    stopWatching?.()
    stopWatching = null
    interval.stop()
    interval = null
  }

  /** Read the machines now and whenever they may join or not any more; returns how to stop. */
  function follow() {
    const stopJoining = watchKind("joining", {
      watching: () => {},
      changed: hydrate,
      down: () => {},
    })
    const stopMode = watch(isCluster, (is) => (is ? startPolling() : stopPolling()), {
      immediate: true,
    })
    void hydrate()
    return () => {
      stopJoining()
      stopMode()
      stopPolling()
    }
  }

  /** Reset to a clean state — used by tests and on workspace switch. */
  function reset() {
    stopPolling()
    mode.value = "standalone"
    sites.value = []
    forgetAway()
    error.value = ""
    lastHydratedAt.value = 0
  }

  /**
   * Mark a site as offline locally + trigger a re-hydrate.
   *
   * Called by WS handlers that detect a worker disconnect (chat / pty
   * proxy close).  The cluster polling cycle is 15 s so a fresh
   * hydrate updates the UI faster than waiting for the next tick.
   * @param {string} nodeId
   */
  async function markSiteOffline(nodeId) {
    if (!nodeId) return
    const idx = sites.value.findIndex((s) => s.nodeId === nodeId)
    if (idx >= 0) {
      // Replace the entry so the reactive array picks up the change.
      sites.value = [
        ...sites.value.slice(0, idx),
        { ...sites.value[idx], status: "unreachable" },
        ...sites.value.slice(idx + 1),
      ]
    }
    try {
      await hydrate()
    } catch {
      /* hydrate already records error */
    }
  }

  return {
    // state
    mode,
    sites,
    error,
    lastHydratedAt,
    away,
    returning,
    goingOn,
    connected,
    newer,
    disconnected,
    unlisted,
    older,
    silent,
    clocks,
    // getters
    isCluster,
    siteCount,
    showPickers,
    siteById,
    hostSite,
    workerSites,
    awayKey,
    listed,
    // actions
    awayOf,
    isThere,
    waitsFor,
    isRemoved,
    stoppingOf,
    isSilent,
    setSilent,
    refreshAway,
    colorFor,
    getSite,
    hydrate,
    startPolling,
    stopPolling,
    reset,
    markSiteOffline,
    follow,
  }
})

export { HOST_SITE_ID, POLL_INTERVAL_MS }
