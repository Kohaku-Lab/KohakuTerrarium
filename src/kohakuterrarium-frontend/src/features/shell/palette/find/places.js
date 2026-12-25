/**
 * What stands in KT besides its sessions: the pages, the Gems and the ways to a new one, each
 * as an entry for `match.js` with `run`. The search of Settings leads there with the same ones.
 */

import { computed } from "vue"

import { useGemsStore } from "@/features/gems/store/gems"
import { openPlace } from "@/features/shell/places/places"
import { setAppMode } from "@/features/shell/rail/useAppMode"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useShellKind } from "@/platform/device/useShellKind"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n, wordsOf } from "@/platform/i18n/i18n"

export function usePlaces() {
  const { t, locale } = useI18n()
  const tabs = useTabsStore()
  const gemStore = useGemsStore()
  const auth = useAuthStore()
  const { hasStudio } = useShellKind()

  /** An entry with the words of `find.words.<id>` and, unless it says another, `find.about.<id>`. */
  const entry = (id, icon, label, run, description = t(`find.about.${id}`)) => ({
    id: `place:${id}`,
    icon,
    label,
    description,
    words: wordsOf(locale.value, `find.words.${id}`),
    run,
  })
  const page = (id, icon, label, place, about) =>
    entry(id, icon, label, () => openPlace(place), about)

  function openTab(tab) {
    setAppMode("terrarium")
    tabs.openTab(tab)
  }

  function openGem(options) {
    setAppMode("terrarium")
    return gemStore.openFirst(options)
  }

  const pages = computed(() => [
    entry("lab", "i-carbon-home", t("lab.rail.lab"), () =>
      openTab({ kind: "dashboard", id: "dashboard" }),
    ),
    page("history", "i-carbon-recently-viewed", t("lab.history.title"), ["history"]),
    page("pearls", "i-carbon-paint-brush", t("pearl.list.title"), ["pearls"]),
    page("waiting", "i-carbon-help", t("question.list"), ["waiting"]),
    page("library", "i-carbon-catalog", t("lab.library.title"), ["library"]),
    entry(
      "graph",
      "i-carbon-network-3",
      t("graph.tab.title"),
      () => openTab({ kind: "graph", id: "graph" }),
      t("lab.graphAll.hint"),
    ),
    ...(hasStudio.value
      ? [page("studio", "i-carbon-tool-box", t("lab.rail.studio"), ["studio"])]
      : []),
    page("settings", "i-carbon-settings", t("common.settings"), ["settings"], ""),
    entry("stats", "i-carbon-chart-bar", t("shell.stats.title"), () =>
      openTab({ kind: "stats", id: "stats" }),
    ),
    ...(auth.isAdmin
      ? [page("admin", "i-carbon-user-admin", t("admin.portal.title"), ["admin"])]
      : []),
    page("guide", "i-carbon-document", t("find.guide"), ["guide"]),
  ])

  const gemWords = () => wordsOf(locale.value, "find.words.gems")
  const newGem = computed(() => ({
    ...entry("gemNew", "", t("find.gemNew"), () => openTab({ kind: "gem", id: "gem" })),
    words: gemWords(),
    gem: "waiting",
  }))
  const gemChat = computed(() =>
    entry("gemChat", "i-carbon-chat", t("palette.gemChat"), () => openGem({ chat: true })),
  )
  const gems = computed(() =>
    gemStore.missing
      ? []
      : [
          ...gemStore.gems.map((gem) => ({
            id: `gem:${gem.id}`,
            gem: gem.state,
            look: gem.look,
            label: gem.name,
            also: "gem",
            description: "Gems",
            words: gemWords(),
            run: () => openTab({ kind: "gem", id: `gem:${gem.id}`, name: gem.name }),
          })),
          ...(gemStore.gems.length ? [] : [newGem.value]),
          gemChat.value,
        ],
  )

  const invite = computed(() =>
    entry(
      "symbiont",
      "i-carbon-partnership",
      t("symbionts.invite"),
      () => openTab({ kind: "symbiont", id: "symbiont" }),
      "",
    ),
  )

  return {
    pages,
    /** The Gems, or the way to a first one, and the way to their chat apps. */
    gems,
    hasGem: computed(() => gemStore.gems.length > 0),
    invite,
    /** Ask for the Gems, unless they are known. */
    load: () => gemStore.loaded || gemStore.missing || gemStore.load(),
  }
}
