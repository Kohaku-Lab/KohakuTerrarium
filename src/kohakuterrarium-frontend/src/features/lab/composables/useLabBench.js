/**
 * The running sessions the lab shows, from the shared live graph feed:
 * sessions, which carried channel traffic lately, what each is about (its
 * digest) and the bench totals. The session a Gem lives in is left out. Holds the feed
 * while the calling component lives.
 */

import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import { useSessionDigests } from "@/features/lab/composables/useSessionDigests"
import { activeSessionIds } from "@/features/lab/model/labActivity"
import { buildSessions } from "@/features/lab/model/labSessions"
import { createVisibilityInterval } from "@/platform/time/useVisibilityInterval"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useSessionNames } from "@/features/shell/store/useSessionNames"
import { useGraphLiveStore } from "@/features/graph/store/live"

const TICK_MS = 2000

export function useLabBench() {
  const live = useGraphLiveStore()
  const conversations = useConversationsStore()
  const { nameOf } = useSessionNames()
  const called = (id, name) => nameOf(id, { given: [name] }) || name
  const now = ref(Date.now())
  let ticker = null

  const sessions = computed(() => {
    // Who keeps a session stands in the list of conversations.
    if (!conversations.runningKnown) return []
    // One that waits for its machine is listed with that machine.
    return buildSessions(live.model, called).filter(
      (s) => s.status !== "away" && !conversations.keptRuntimeIds.has(s.id),
    )
  })
  const active = computed(() => activeSessionIds(sessions.value, live.pulses, now.value))
  const digests = useSessionDigests(sessions)
  const totals = computed(() => ({
    running: sessions.value.length,
    creatures: sessions.value.reduce((n, s) => n + s.size, 0),
    busy: sessions.value.reduce((n, s) => n + (s.counts.busy || 0), 0),
    machines: new Set(sessions.value.flatMap((s) => s.hosts)).size,
  }))
  // Null until the feed's first snapshot, so that snapshot is not read as the running set changing.
  const runningKey = computed(() =>
    live.snapshot && conversations.runningKnown ? sessions.value.map((s) => s.id).join(",") : null,
  )

  onMounted(() => {
    live.acquire()
    ticker = createVisibilityInterval(() => (now.value = Date.now()), TICK_MS)
    ticker.start()
  })
  onBeforeUnmount(() => {
    live.release()
    ticker?.stop()
  })

  return {
    live,
    sessions,
    active,
    digests,
    totals,
    runningKey,
    loading: computed(() => live.loading || !conversations.runningKnown),
  }
}
