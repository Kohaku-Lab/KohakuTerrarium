/**
 * The latest saved sessions for the lab: rows as History shows them, the
 * total, quick starts from their configs, and view / resume. A row whose session
 * runs carries it as `live`, and resuming it opens that one. Re-reads when
 * `refreshKey` changes from one value to another (a session started or
 * ended; its first value after null is not a change) and when a machine
 * leaves or comes back. Another host or login
 * starts from an empty list. A session deleted
 * elsewhere in the window leaves the list at once, then the list is read
 * again. Older replies are dropped. The session a Gem lives in is left out.
 */

import { computed, onMounted, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import { quickStarts } from "@/features/lab/model/quickStarts"
import { historyRow, liveOf, resumeNode } from "@/features/history/list/historyRows"
import { useClusterStore } from "@/features/cluster/store/cluster"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { useSessionDeleteStore } from "@/features/shell/store/sessionDelete"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { sessionAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

export const RECENT_LIMIT = 12

export function useRecentSessions(refreshKey) {
  const { t } = useI18n()
  const tabs = useTabsStore()
  const conversations = useConversationsStore()
  const deletes = useSessionDeleteStore()
  const cluster = useClusterStore()
  const sessions = ref([])
  const total = ref(0)
  const loading = ref(false)
  const error = ref("")
  const resuming = ref("")
  let request = 0

  const rows = computed(() =>
    sessions.value.map((s) => {
      const row = historyRow(s)
      const live = liveOf(s, conversations.liveBySavedName)
      // One that another machine has taken runs before the list is read again.
      return { ...row, live, status: live && row.status === "away" ? "running" : row.status }
    }),
  )
  const starts = computed(() => quickStarts(sessions.value))

  async function load() {
    const mine = ++request
    loading.value = true
    error.value = ""
    try {
      const data = await sessionAPI.list({ limit: RECENT_LIMIT, sort: "last_active" })
      if (mine !== request) return
      const listed = data?.sessions || []
      sessions.value = listed.filter((s) => !s.kept_by)
      total.value = (data?.total ?? listed.length) - (listed.length - sessions.value.length)
    } catch (err) {
      if (mine === request) error.value = err?.response?.data?.detail || err?.message || String(err)
    } finally {
      if (mine === request) loading.value = false
    }
  }

  function view(row) {
    tabs.openTab({
      kind: "session-viewer",
      id: `session:${row.key}`,
      name: row.key,
      config_name: row.label,
    })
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
        attachMode: "chat",
        onNode: resumeNode(session, "", cluster.connected),
      })
    } catch (err) {
      ElMessage.error(
        t("sessions.resumeFailed", {
          message: err?.response?.data?.detail || err?.message || String(err),
        }),
      )
    } finally {
      resuming.value = ""
    }
  }

  watch(refreshKey, (next, prev) => {
    if (prev != null) load()
  })
  watch(
    () => cluster.awayKey,
    () => load(),
  )
  watch(getRuntimeScope, () => {
    sessions.value = []
    total.value = 0
    load()
  })
  watch(
    () => deletes.completed,
    (gone) => {
      if (!gone) return
      sessions.value = sessions.value.filter((s) => s.name !== gone.name)
      load()
    },
  )
  onMounted(load)

  return { rows, total, loading, error, resuming, starts, load, view, resume, openHistory }
}
