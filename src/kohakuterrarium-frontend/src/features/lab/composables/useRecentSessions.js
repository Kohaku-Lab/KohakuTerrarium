/**
 * The latest saved sessions for the lab: rows as History shows them, the
 * total, quick starts from their configs, and view / resume. A row whose session
 * runs carries it as `live`, and resuming it opens that one. Re-reads when
 * `refreshKey` changes from one value to another (a session started or
 * ended; its first value after null is not a change) and when a machine
 * leaves or comes back, and when the server is back. Another host or login
 * starts from an empty list. A session deleted
 * elsewhere in the window leaves the list at once, then the list is read
 * again, and one renamed there shows its new name; what another window did is read
 * once the server tells of it. Older replies are dropped. The session a Gem lives in
 * and the ones the user put away are left out.
 */

import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import { quickStarts } from "@/features/newSession/quickStarts"
import { historyRow, liveOf, resumeNode, statusNow } from "@/state/sessions/saved/historyRows"
import { useComingBack } from "@/features/history/list/useComingBack"
import { openSaved } from "@/state/sessions/saved/openSaved"
import { useClusterStore } from "@/state/machines/cluster"
import { tellNotResumed } from "@/state/resume/notResumed"
import { useConversationsStore } from "@/state/sessions/conversations"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { useSessionMarksStore } from "@/state/sessions/saved/sessionMarks"
import { fromSidebar } from "@/state/sessions/sidebarStart"
import { useListInStep } from "@/state/sessions/saved/useListInStep"
import { useTabsStore } from "@/state/tabs/tabs"
import { sessionAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import { SERVER_BACK } from "@/platform/pageVersion/pageVersion"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

export const RECENT_LIMIT = 12
/** How many more are read when all of those run. */
const MORE = 48

export function useRecentSessions(refreshKey) {
  const { t } = useI18n()
  const tabs = useTabsStore()
  const conversations = useConversationsStore()
  const cluster = useClusterStore()
  const marks = useSessionMarksStore()
  const sessions = ref([])
  const total = ref(0)
  /** How many the user put away. */
  const away = ref(0)
  const loading = ref(false)
  const error = ref("")
  const resuming = ref("")
  let request = 0

  const rows = computed(() =>
    sessions.value.map((s) => {
      const row = historyRow(s, t)
      const live = liveOf(s, conversations.liveBySavedName)
      return { ...row, live, status: statusNow(row, live) }
    }),
  )
  /** Whether none of the newest rests, though there are older ones. */
  function onlyRunning(data) {
    const found = data?.sessions || []
    return (
      data?.total > found.length &&
      found.every((s) => s.status === "running" || liveOf(s, conversations.liveBySavedName))
    )
  }
  const starts = computed(() => quickStarts(sessions.value))

  async function load() {
    const mine = ++request
    loading.value = true
    error.value = ""
    try {
      const newest = (limit) =>
        sessionAPI.list({ limit, sort: "last_active", gems: false, hidden: false })
      let data = await fromSidebar("recent", () => newest(RECENT_LIMIT))
      if (mine === request && onlyRunning(data)) data = await newest(RECENT_LIMIT + MORE)
      if (mine !== request) return
      sessions.value = data?.sessions || []
      total.value = data?.total ?? sessions.value.length
      away.value = data?.hidden || 0
    } catch (err) {
      if (mine === request) error.value = err?.response?.data?.detail || err?.message || String(err)
    } finally {
      if (mine === request) loading.value = false
    }
  }

  function openHistory() {
    tabs.openTab({ kind: "saved-sessions", id: "saved-sessions" })
  }

  async function resume(row) {
    if (resuming.value) return
    resuming.value = row.key
    try {
      if (row.live) {
        await conversations.openSurface(row.live, "chat")
        return
      }
      const session = sessions.value.find((s) => s.name === row.key)
      await tabs.createSession({
        kind: "resume",
        sessionName: row.key,
        converting: row.converts ? { label: row.label } : undefined,
        attachMode: "chat",
        onNode: resumeNode(session, "", cluster.connected),
      })
    } catch (err) {
      tellNotResumed(t, err)
    } finally {
      resuming.value = ""
    }
  }

  watch(refreshKey, (next, prev) => {
    if (prev != null) load()
  })
  watch([() => cluster.awayKey, () => marks.version], () => load())
  watch(getRuntimeScope, () => {
    sessions.value = []
    total.value = 0
    away.value = 0
    load()
  })
  useListInStep(sessions, () => load())
  useComingBack(rows, load)
  useServerChanged(["saved_sessions"], load, { filled: true })
  onMounted(() => {
    window.addEventListener(SERVER_BACK, load)
    load()
  })
  onBeforeUnmount(() => window.removeEventListener(SERVER_BACK, load))

  return {
    rows,
    total,
    away,
    loading,
    error,
    resuming,
    starts,
    load,
    view: openSaved,
    resume,
    openHistory,
  }
}
