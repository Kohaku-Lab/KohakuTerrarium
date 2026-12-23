import { onBeforeUnmount, watch } from "vue"

import { prunePages, restorePages, visitPage } from "@/platform/navigation/stack"
import { currentPages, savedPages, setPages } from "@/platform/navigation/touchHistory"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { parseTabId } from "@/features/shell/tabs/store/tabsUrl"

/**
 * Let the browser's Back move between a phone's pages: from a session to where
 * it was opened, and from there to the Lab. Used by the phone shell while it is
 * on screen; the tabs store stays the source of what is shown.
 */
export function useTouchNav() {
  const tabs = useTabsStore()
  const isOpen = (id) => tabs.isOpen(id)

  function show(id) {
    if (tabs.activeId === id) return
    if (isOpen(id)) tabs.activateTab(id)
    else tabs.openTab(parseTabId(id))
  }

  watch(
    [() => tabs.activeId, () => tabs.tabs.map((tab) => tab.id).join(",")],
    ([active]) => {
      if (!active) return
      const pages = currentPages()
      const next = pages
        ? visitPage(prunePages(pages, isOpen), active)
        : restorePages(savedPages(), active, isOpen)
      if (String(next) !== String(pages)) setPages(next, show)
    },
    { immediate: true },
  )

  onBeforeUnmount(() => setPages(null, null))
}
