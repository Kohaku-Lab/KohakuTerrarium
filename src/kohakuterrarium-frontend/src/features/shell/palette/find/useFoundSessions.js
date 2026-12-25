/**
 * Saved and running sessions for the search of the shell, by the same request as History: the
 * latest ones without those put away, and all that answer `text()`, in Studio its own
 * conversations too. What another server said is not shown.
 */

import { computed, ref, watch } from "vue"

import { plainLine } from "@/features/chat/message/plainText"
import { historyRow, liveOf, whenLabel } from "@/features/history/list/historyRows"
import { openSaved } from "@/features/history/list/openSaved"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useSessionMarksStore } from "@/features/shell/store/sessionMarks"
import { useAsked } from "@/features/shell/palette/find/useAsked"
import { openCreatureInStudio, placeIn } from "@/features/shell/rail/studioDoor"
import { setAppMode, useAppMode } from "@/features/shell/rail/useAppMode"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { sessionAPI } from "@/platform/api/api"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { useI18n } from "@/platform/i18n/i18n"

const RECENT = 5
const FOUND = 8

export function useFoundSessions(isOpen, text) {
  const { t } = useI18n()
  const { inStudio } = useAppMode()
  const conversations = useConversationsStore()
  const marks = useSessionMarksStore()
  const recent = ref({ scope: null, sessions: [], total: 0 })
  const { found, looking, reading, failed, again } = useAsked(
    isOpen,
    text,
    async (search, read) => {
      const answer = await sessionAPI.list({
        search,
        limit: FOUND,
        read,
        studio: inStudio.value,
      })
      if (!read) return answer
      // What is on the screen stays where it is, and what is found later comes below.
      const shown = found.value.answer?.sessions || []
      const later = answer.sessions.filter(({ name }) => !shown.some((one) => one.name === name))
      return { ...answer, sessions: [...shown, ...later].slice(0, FOUND) }
    },
    ({ unread, sessions }) => (sessions.length < FOUND ? unread : 0),
  )

  /** Whether this server has said what it has saved. */
  const known = computed(() => recent.value.scope === getRuntimeScope())

  async function readRecent(refresh = false) {
    const scope = getRuntimeScope()
    const answer = await sessionAPI
      .list({ limit: RECENT, refresh, gems: false, hidden: false })
      .catch(() => null)
    if (scope !== getRuntimeScope()) return
    if (answer || !known.value)
      recent.value = {
        scope,
        sessions: answer?.sessions || [],
        total: answer ? (answer.total || 0) + (answer.hidden || 0) : null,
      }
  }

  const isLive = (session) => Boolean(liveOf(session, conversations.liveBySavedName))

  /** What is listed now, then again with what running sessions said since. */
  async function opened() {
    await readRecent()
    if (!isOpen() || !recent.value.sessions.some(isLive)) return
    await readRecent(true)
    await again()
  }

  watch(
    isOpen,
    (open) => {
      if (open) void opened()
    },
    { immediate: true },
  )
  function entryOf(session, search = "") {
    const row = historyRow(session, t)
    const live = liveOf(session, conversations.liveBySavedName)
    return {
      id: `session:${row.key}`,
      icon: "i-carbon-chat",
      label: row.label,
      description: [
        row.studio && t(`history.studio.${row.studio.part}`, { name: row.studio.creature }),
        marks.isHidden(row.key) && t("marks.hidden"),
        whenLabel(row.lastActive, t),
        row.damage && t(`history.damage.${row.damage}`),
        row.agents > 1 && row.agentNames.join(", "),
        row.projectName,
        plainLine(row.said) || row.line || row.asked,
      ]
        .filter(Boolean)
        .join(" · "),
      live: Boolean(live),
      run: async () => {
        const place = row.studio?.now && placeIn(row.studio)
        if (place && (await openCreatureInStudio(place))) return
        setAppMode("terrarium")
        return live ? conversations.openSurface(live, "chat") : openSaved(row, search)
      },
    }
  }

  const allOf = (search, total) => ({
    id: "session:all",
    icon: "i-carbon-recently-viewed",
    label: t("find.all", { n: total }),
    run: () => {
      const tab = { kind: "saved-sessions", id: "saved-sessions", studio: inStudio.value }
      setAppMode("terrarium")
      useTabsStore().openTab({ ...tab, search, project: "" })
    },
  })

  return {
    known,
    looking,
    /** Whether something may still be found in sessions the server reads for the first time. */
    reading,
    failed,
    /** Whether nothing was ever saved here. */
    none: computed(() => known.value && recent.value.total === 0),
    recent: computed(() => recent.value.sessions.map((session) => entryOf(session))),
    found: computed(() => {
      const { sessions = [], total = 0 } = found.value.answer || {}
      const all = total > sessions.length ? [allOf(found.value.text, total)] : []
      const { text: asked } = found.value
      return [...sessions.map((session) => entryOf(session, asked)), ...all]
    }),
  }
}
