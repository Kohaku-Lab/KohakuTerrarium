/**
 * Persist the macro shell's tab list + active id in the browser (`keptTabs`).
 *
 * Replaces the earlier URL-query approach so the address bar stays
 * clean.
 *
 * Listens for the ``kt:tabs:dirty`` event the store dispatches on
 * every CRUD action (debounced 50 ms to coalesce bursts during reorder
 * + open + activate sequences), and at once when the page is left.
 */

import { onBeforeUnmount, onMounted } from "vue"

import { setAppMode, useAppMode } from "@/state/tabs/useAppMode"
import { keepTabs, readKeptTabs } from "@/state/tabs/keptTabs"
import { useTabsStore } from "@/state/tabs/tabs"

const DEBOUNCE_MS = 50

/** The kind of the tab this window opens on: the saved one, or the home tab. */
export function restoredTabKind() {
  const { tabs = [], activeId } = readKeptTabs() || {}
  return tabs.find((tab) => tab.id === activeId)?.kind || "dashboard"
}

export function useTabPersistence() {
  const tabs = useTabsStore()
  let timer = null

  function onDirty() {
    clearTimeout(timer)
    timer = setTimeout(keep, DEBOUNCE_MS)
  }

  function keep() {
    timer = null
    keepTabs(tabs.serializeToStorage())
  }

  function onLeave() {
    if (timer === null) return
    clearTimeout(timer)
    keep()
  }

  function loadFromStorage() {
    tabs.loadFromStorage(readKeptTabs())
    // Default Dashboard tab when the user has never opened anything,
    // so the shell never starts in a totally-empty state. Doing this
    // here rather than the host component guarantees ordering — the
    // load-from-storage has finished before we add the default.
    if (tabs.tabs.length === 0) {
      const { appMode } = useAppMode()
      const mode = appMode.value
      tabs.openTab({ kind: "dashboard", id: "dashboard" })
      setAppMode(mode)
    }
  }

  onMounted(() => {
    if (typeof window !== "undefined") {
      window.addEventListener("kt:tabs:dirty", onDirty)
      window.addEventListener("pagehide", onLeave)
    }
    loadFromStorage()
  })

  onBeforeUnmount(() => {
    if (typeof window !== "undefined") {
      window.removeEventListener("kt:tabs:dirty", onDirty)
      window.removeEventListener("pagehide", onLeave)
    }
    clearTimeout(timer)
  })
}
