import { computed, ref, watch } from "vue"

const activeStates = new Set(["waiting", "running"])
/** What the turn of a session does: its state, or "outage" while the service of its model is silent. */
const doingOf = (turn) =>
  turn?.state === "running" && turn.outage && !turn.outage.who ? "outage" : turn?.state
const knownStates = new Set([
  ...activeStates,
  "idle",
  "completed",
  "failed",
  "stopped",
  "interrupted",
])
const millis = (value) => (typeof value === "number" ? value : Date.parse(value))

export function formatTurnElapsed(startedAt, endedAt, waitedSeconds = 0) {
  const duration = millis(endedAt) - millis(startedAt) - waitedSeconds * 1000
  if (!Number.isFinite(duration)) return ""
  const seconds = Math.floor(Math.max(0, duration) / 1000)
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const pad = (value) => String(value).padStart(2, "0")
  return hours ? `${hours}:${pad(minutes)}:${pad(seconds % 60)}` : `${minutes}:${pad(seconds % 60)}`
}

export function useRailTurn(getInstance) {
  const turn = computed(() => (getInstance().is_live ? getInstance().turn : null))
  const state = computed(() => (knownStates.has(turn.value?.state) ? turn.value.state : null))
  const now = ref(Date.now())
  watch(
    () => activeStates.has(state.value) && turn.value?.started_at != null,
    (active, _, onCleanup) => {
      if (!active) return
      now.value = Date.now()
      const timer = setInterval(() => {
        now.value = Date.now()
      }, 1000)
      onCleanup(() => clearInterval(timer))
    },
    { immediate: true },
  )
  const elapsed = computed(() => {
    if (!activeStates.has(state.value)) return ""
    // The time in which a model's service was waited for is no work.
    const { started_at, now: serverNow, waits_since, waited_s } = turn.value
    const offset = millis(serverNow) - getInstance()._receivedAt
    const end = now.value + (Number.isFinite(offset) ? offset : 0)
    return formatTurnElapsed(started_at, waits_since || end, waited_s || 0)
  })
  const doing = computed(() => state.value && doingOf(turn.value))
  /** When a session that rests was last at work. */
  const restsSince = computed(() => {
    if (!state.value || activeStates.has(state.value)) return null
    return turn.value.ended_at || getInstance().last_active || null
  })
  return { state: doing, elapsed, restsSince }
}
