/** Pearls of all sessions for the search of the shell, by their titles. */

import { computed } from "vue"

import { pearlIcon } from "@/features/canvas/cards/pearlText"
import { pearlTab } from "@/features/canvas/alone/pearlTab"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"
import { historyRow, knownBy, whenLabel } from "@/features/history/list/historyRows"
import { useAsked } from "@/features/shell/palette/find/useAsked"
import { setAppMode } from "@/features/shell/rail/useAppMode"
import { projectLabel } from "@/features/shell/store/projectName"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useI18n } from "@/platform/i18n/i18n"

const FOUND = 5

export function useFoundPearls(isOpen, text) {
  const { t } = useI18n()
  const { found, looking, failed } = useAsked(isOpen, text, (search) =>
    pearlsAPI.everywhere({ search, title_only: true, limit: FOUND }),
  )

  function entryOf(pearl, session) {
    const made = pearl.made_at ? new Date(pearl.made_at * 1000).toISOString() : ""
    const about = [
      whenLabel(made, t),
      t(`pearl.kind.${pearl.kind}`),
      projectLabel(session.project),
      knownBy(historyRow(session)),
    ]
    return {
      id: `pearl:${pearl.same_as}`,
      icon: pearlIcon(pearl.kind),
      label: pearl.title || t("pearl.name"),
      description: about.filter(Boolean).join(" · "),
      run: () => {
        setAppMode("terrarium")
        useTabsStore().openTab(pearlTab({ ...pearl, pearl: pearl.pearl_id }))
      },
    }
  }

  const allOf = (search) => ({
    id: "pearl:all",
    icon: "i-carbon-paint-brush",
    label: t("find.morePearls"),
    run: () => {
      setAppMode("terrarium")
      useTabsStore().openTab({ kind: "pearls", id: "pearls", search })
    },
  })

  return {
    looking,
    failed,
    found: computed(() => {
      const { pearls = [], sessions, total } = found.value.answer || {}
      const entries = pearls.map((pearl) => entryOf(pearl, sessions[pearl.session]))
      return total > pearls.length ? [...entries, allOf(found.value.text)] : entries
    }),
  }
}
