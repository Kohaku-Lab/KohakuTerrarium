/**
 * useSessionEventStream — websocket bridge to ``/ws/sessions/{name}/events``.
 *
 * Subscribes to live append-events from a running session. Optional
 * ``agent`` filter is forwarded to the backend so a viewer focused on
 * one creature is not flooded by sibling agents in a terrarium.
 *
 * Lossy by design: when the buffer overflows or the connection
 * disconnects, recent events are kept and older ones drop. The trace
 * viewer's timeline reads from the persistent event log on demand;
 * this stream only feeds the "↓ N new" banner + auto-scroll while
 * Live attach is on.
 *
 * Backend emits:
 *   {type: "subscribed", session_name, agent}
 *   {type: "event", key, event}
 *   {type: "error", reason?, message}
 */

import { computed, onUnmounted, ref } from "vue"

import { lastingSocket } from "@/platform/ws/lastingSocket"
import { openSocket } from "@/platform/ws/wsUrl"

const BUFFER_SIZE = 500

export function useSessionEventStream() {
  /** Reactive stream state — components bind to these. */
  const events = ref([])
  const subscribed = ref(false)
  const error = ref("")
  const newSinceLastClear = ref(0)

  let path = ""

  const line = lastingSocket(() => openSocket(path), {
    opened: () => (error.value = ""),
    message: ({ data }) => take(data),
    closed() {
      subscribed.value = false
    },
  })
  const connected = computed(() => line.status.value === "open")

  function take(raw) {
    let data
    try {
      data = JSON.parse(raw)
    } catch {
      return
    }
    if (data.type === "subscribed") {
      subscribed.value = true
    } else if (data.type === "error") {
      error.value = data.message || data.reason || "Unknown WS error"
    } else if (data.type === "event") {
      events.value.push({ key: data.key, event: data.event })
      newSinceLastClear.value += 1
      if (events.value.length > BUFFER_SIZE) events.value = events.value.slice(-BUFFER_SIZE)
    }
  }

  function attach(sessionName, agent = null) {
    if (!sessionName) return
    detach()
    path = `/ws/sessions/${encodeURIComponent(sessionName)}/events`
    if (agent) path += `?agent=${encodeURIComponent(agent)}`
    events.value = []
    newSinceLastClear.value = 0
    error.value = ""
    line.open()
  }

  const detach = () => line.close()

  function clearNewCounter() {
    newSinceLastClear.value = 0
  }

  onUnmounted(detach)

  return {
    events,
    connected,
    subscribed,
    error,
    newSinceLastClear,
    attach,
    detach,
    clearNewCounter,
  }
}
