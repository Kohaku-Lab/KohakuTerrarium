/**
 * Saved and running sessions for the search of the shell, by the same request as History: the
 * latest ones, and those that answer `text()`. A reply that comes after a newer question, or
 * from another server, is dropped.
 */

import { computed, ref, watch } from "vue"

import { historyRow, liveOf, whenLabel } from "@/features/history/list/historyRows"
import { openSaved } from "@/features/history/list/openSaved"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { setAppMode } from "@/features/shell/rail/useAppMode"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { sessionAPI } from "@/platform/api/api"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { useI18n } from "@/platform/i18n/i18n"

const RECENT = 5
const FOUND = 8
const PAUSE_MS = 200

export function useFoundSessions(isOpen, text) {
  const { t } = useI18n()
  const conversations = useConversationsStore()
  const recent = ref({ scope: null, sessions: [], total: 0 })
  const found = ref({ text: "", sessions: [], total: 0 })
  const looking = ref(false)
  const failed = ref(false)
  let asked = 0
  let timer = null

  /** Whether this server has said what it has saved. */
  const known = computed(() => recent.value.scope === getRuntimeScope())

  async function readRecent(refresh = false) {
    const scope = getRuntimeScope()
    // More than are shown: the session a Gem lives in is left out.
    const answer = await sessionAPI.list({ limit: RECENT * 2, refresh }).catch(() => null)
    if (scope !== getRuntimeScope()) return
    if (answer || !known.value)
      recent.value = { scope, sessions: answer?.sessions || [], total: answer?.total ?? null }
  }

  const isLive = (session) => Boolean(liveOf(session, conversations.liveBySavedName))

  /** What is listed now, then again with what running sessions said since. */
  async function opened() {
    await readRecent()
    if (!isOpen() || !recent.value.sessions.some(isLive)) return
    await readRecent(true)
    if (isOpen() && text() && found.value.text === text()) await search(text())
  }

  async function search(wanted) {
    const mine = ++asked
    try {
      const answer = await sessionAPI.list({ search: wanted, limit: FOUND })
      if (mine !== asked) return
      found.value = { text: wanted, sessions: answer?.sessions || [], total: answer?.total || 0 }
      failed.value = false
    } catch {
      if (mine === asked) failed.value = true
    } finally {
      if (mine === asked) looking.value = false
    }
  }

  watch(
    isOpen,
    (open) => {
      if (open) void opened()
    },
    { immediate: true },
  )
  watch(
    () => (isOpen() ? text() : ""),
    (wanted) => {
      asked += 1
      clearTimeout(timer)
      failed.value = false
      looking.value = Boolean(wanted)
      if (wanted) timer = setTimeout(() => search(wanted), PAUSE_MS)
      else found.value = { text: "", sessions: [], total: 0 }
    },
    { immediate: true },
  )

  function entryOf(session) {
    const row = historyRow(session)
    const live = liveOf(session, conversations.liveBySavedName)
    return {
      id: `session:${row.key}`,
      icon: "i-carbon-chat",
      label: row.label,
      description: [
        whenLabel(row.lastActive, t),
        row.agents > 1 && row.agentNames.join(", "),
        row.projectName,
        row.line || row.asked,
      ]
        .filter(Boolean)
        .join(" · "),
      live: Boolean(live),
      run: () => {
        setAppMode("terrarium")
        return live ? conversations.openSurface(live, "chat") : openSaved(row)
      },
    }
  }

  const allOf = ({ text: search, total }) => ({
    id: "session:all",
    icon: "i-carbon-recently-viewed",
    label: t("find.all", { n: total }),
    run: () => {
      setAppMode("terrarium")
      const tab = { kind: "saved-sessions", id: "saved-sessions" }
      useTabsStore().openTab({ ...tab, search, project: "" })
    },
  })

  return {
    known,
    looking,
    failed,
    /** Whether nothing was ever saved here. */
    none: computed(() => known.value && recent.value.total === 0),
    recent: computed(() =>
      recent.value.sessions
        .filter((session) => !session.kept_by)
        .slice(0, RECENT)
        .map(entryOf),
    ),
    found: computed(() => {
      const { sessions, total } = found.value
      return [...sessions.map(entryOf), ...(total > sessions.length ? [allOf(found.value)] : [])]
    }),
  }
}
