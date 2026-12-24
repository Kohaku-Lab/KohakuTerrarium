/**
 * The running sessions the lab shows, from the shared live graph feed:
 * sessions, which carried channel traffic lately, what each is about (`digests`: its summary
 * and when it was last active, by session id) and how many creatures work. The session a Gem lives in
 * is left out. Holds the feed while the calling component lives.
 */

import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import { plainLine } from "@/features/chat/message/plainText"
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
  const digests = computed(() =>
    Object.fromEntries(
      conversations.liveRows.map((row) => [
        row.runtime_id,
        { summary: plainLine(row.summary), lastActive: row.last_active },
      ]),
    ),
  )
  const busy = computed(() => sessions.value.reduce((n, s) => n + (s.counts.busy || 0), 0))
  // Null until the first list of them, so that list is not read as the running set changing.
  const runningKey = computed(() =>
    conversations.runningKnown
      ? conversations.ownLiveRows
          .map((row) => row.runtime_id)
          .sort()
          .join()
      : null,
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
    busy,
    runningKey,
    loading: computed(() => live.loading || !conversations.runningKnown),
  }
}
