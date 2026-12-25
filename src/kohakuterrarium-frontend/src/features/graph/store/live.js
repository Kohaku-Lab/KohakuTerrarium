/**
 * Live runtime-graph feed shared by every graph view: one snapshot, one
 * `/ws/runtime/graph` connection (reference counted), a status refresh when
 * the server reports a change,
 * per-channel last message and one-shot pulse timestamps.
 */

import { defineStore } from "pinia"
import { computed, reactive, ref, shallowRef } from "vue"

import { lastingWatch } from "@/platform/ws/lastingWatch"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { runtimeGraphAPI } from "@/platform/api/api"
import { buildGraphModel, channelNodeId } from "@/features/graph/model/data/model"
import { useConversationsStore } from "@/state/sessions/conversations"
import { waiterKey } from "@/features/waiting/model"
import { plainLine } from "@/state/message/plainText"
import { creaturesOf } from "@/state/waiting/shownWho"
import { useWaiting } from "@/features/waiting/useWaiting"
import { lastingSocket } from "@/platform/ws/lastingSocket"
import { TOGETHER_MS, createChangePoller } from "@/platform/ws/serverChanges/poller"
import { openSocket } from "@/platform/ws/wsUrl"

/** Engine events after which the snapshot is re-read. */
export const REFRESH_EVENTS = new Set([
  "topology_changed",
  "creature_added",
  "creature_started",
  "creature_stopped",
  "output_wire_added",
  "output_wire_removed",
  "parent_link_changed",
  "session_kind_changed",
])

/** `snapshot` with the facts of `turns` in their creatures; everything else is the same object. */
function withTurns(snapshot, turns) {
  if (!turns.size) return snapshot
  const graphs = (snapshot.graphs || []).map((graph) => {
    if (!graph.creatures?.some((c) => turns.has(c.creature_id))) return graph
    const creatures = graph.creatures.map((c) =>
      turns.has(c.creature_id) ? { ...c, ...turns.get(c.creature_id).facts } : c,
    )
    return { ...graph, creatures }
  })
  return { ...snapshot, graphs }
}

const REFRESH_DEBOUNCE_MS = 150
const STATUS_POLL_MS = 4000

export const useGraphLiveStore = defineStore("graphLive", () => {
  const snapshot = shallowRef(null)
  const loading = ref(false)
  const error = ref("")
  const lastMessages = reactive({})
  const pulses = reactive({})

  // Who waits for the user is known in one place; as text, for most changes there keep it.
  const waiting = useWaiting()
  const conversations = useConversationsStore()
  const waiters = computed(() =>
    JSON.stringify(
      waiting.items.value
        .flatMap((item) => creaturesOf(item).map((who) => waiterKey(item.sessionId, who)))
        .sort(),
    ),
  )
  const model = computed(() => {
    const keys = new Set(JSON.parse(waiters.value))
    const asks = (raw, ids) => ids.some((id) => keys.has(waiterKey(id, raw.name)))
    return buildGraphModel(snapshot.value || { graphs: [] }, asks)
  })

  let refs = 0
  let refreshTimer = null
  let inflight = null
  let poll = null
  let lastSnapshotText = ""
  // What the socket told of each creature's turn, and after how many requests it came:
  // an answer asked for before that may not know it.
  const turns = new Map()
  let requests = 0
  let runtimeGeneration = 0

  lastingWatch(
    getRuntimeScope,
    () => {
      runtimeGeneration++
      inflight = null
      snapshot.value = null
      lastSnapshotText = ""
      turns.clear()
      loading.value = false
      error.value = ""
      for (const id of Object.keys(lastMessages)) delete lastMessages[id]
      for (const id of Object.keys(pulses)) delete pulses[id]
    },
    { flush: "sync" },
  )

  /** Show a snapshot, with the turns told since it was asked for by request number `asked`. */
  function take(data, asked) {
    for (const [id, told] of turns) if (told.after < asked) turns.delete(id)
    const text = JSON.stringify(data)
    if (text === lastSnapshotText) return
    lastSnapshotText = turns.size ? "" : text
    snapshot.value = withTurns(data, turns)
  }

  /** A turn began, asks the user, goes on or ended: only its creature changes. */
  function tookTurn({ creature_id: id, payload }) {
    if (!id || !payload) return
    turns.set(id, { after: requests, facts: payload })
    if (!snapshot.value) return
    lastSnapshotText = ""
    snapshot.value = withTurns(snapshot.value, new Map([[id, turns.get(id)]]))
  }

  /** Read the snapshot; resolves to `false` when it was not replaced. */
  async function refresh() {
    if (inflight) return inflight
    const generation = runtimeGeneration
    loading.value = !snapshot.value
    const asked = ++requests
    const request = runtimeGraphAPI
      .snapshot()
      .then((data) => {
        if (generation !== runtimeGeneration) return false
        take(data, asked)
        error.value = ""
        return true
      })
      .catch((err) => {
        if (generation !== runtimeGeneration) return false
        error.value = err?.response?.data?.detail || err?.message || String(err)
        return false
      })
      .finally(() => {
        if (generation !== runtimeGeneration || inflight !== request) return
        loading.value = false
        inflight = null
      })
    inflight = request
    return request
  }

  function scheduleRefresh(delay = REFRESH_DEBOUNCE_MS) {
    if (refreshTimer) clearTimeout(refreshTimer)
    refreshTimer = setTimeout(() => {
      refreshTimer = null
      if (poll) poll.changed()
      else refresh()
    }, delay)
  }

  function handleEvent(event) {
    if (!event || typeof event !== "object") return
    if (event.type === "snapshot" && event.snapshot) {
      // It comes before every event of its socket.
      take(event.snapshot, Infinity)
      loading.value = false
      error.value = ""
      return
    }
    if (event.type === "creature_turn") return tookTurn(event)
    if (event.type === "channel_message") {
      const sessionId = model.value.memberToSession[event.graph_id] || event.graph_id
      const id = channelNodeId(sessionId, event.channel)
      const previous = lastMessages[id]
      lastMessages[id] = {
        sender: event.sender || "",
        preview: plainLine(
          event.content_preview ||
            (typeof event.content === "string" ? event.content.slice(0, 160) : ""),
        ),
        ts: event.timestamp || new Date().toISOString(),
        received: (previous?.received || 0) + 1,
      }
      pulses[id] = Date.now()
      return
    }
    if (REFRESH_EVENTS.has(event.type)) scheduleRefresh()
  }

  // It begins with a snapshot, so only a socket that is lost needs a request.
  const line = lastingSocket(() => openSocket("/ws/runtime/graph"), {
    rests: true,
    message({ data }) {
      try {
        handleEvent(JSON.parse(data))
      } catch {
        /* non-JSON frames carry nothing for the graph */
      }
    },
    closed: (why) => why === "lost" && void refresh(),
  })

  function acquire() {
    refs += 1
    if (refs !== 1) return
    loading.value = !snapshot.value
    conversations.startPolling()
    line.open()
    poll = createChangePoller("runtime_graph", () => refresh(), STATUS_POLL_MS, {
      spacing: TOGETHER_MS,
    })
    poll.start()
  }

  function release() {
    refs = Math.max(0, refs - 1)
    if (refs !== 0) return
    poll?.stop()
    poll = null
    if (refreshTimer) clearTimeout(refreshTimer)
    refreshTimer = null
    conversations.stopPolling()
    line.close()
  }

  return {
    snapshot,
    model,
    loading,
    error,
    wsStatus: line.status,
    lastMessages,
    pulses,
    refresh,
    scheduleRefresh,
    handleEvent,
    acquire,
    release,
  }
})
