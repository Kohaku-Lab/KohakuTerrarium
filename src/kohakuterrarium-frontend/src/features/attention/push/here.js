/**
 * Tells the server where the user is: whether they are at this page, and which sessions it
 * shows. So it sends no notification to a device whose page is in front, nor about what
 * somebody has before them on another one.
 */

import { computed, effectScope, watch } from "vue"

import { keptPush } from "@/features/attention/push/kept"
import { clearSettled } from "@/features/attention/store/noticeWorker"
import { useAppMode } from "@/features/shell/rail/useAppMode"
import { useInstancesStore } from "@/features/shell/store/instances"
import { matchesInstance } from "@/features/shell/store/matchesInstance"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { inSight } from "@/platform/device/pageInSight"
import { sayHere } from "@/platform/ws/serverChanges/feed"

// As long as the server takes somebody for being at a page they do not touch.
const AWAY_MS = 60_000
const TOUCHES = ["pointerdown", "keydown", "wheel", "touchmove"]

let touchedAt = Date.now()
/** The ids of the sessions the page shows; null until it follows them. */
let sessions = null

/** By what the server knows what a tab shows; "" for a tab that shows no conversation. */
function shownBy(tab) {
  switch (tab?.kind) {
    case "attach": {
      // One that does not run here only says so.
      const runs = useInstancesStore().list.some((one) => matchesInstance(one, tab.target))
      return runs ? tab.target : ""
    }
    case "session-viewer":
      return tab.name
    case "gem":
    case "symbiont":
      return tab.id
    default:
      return ""
  }
}

function touched() {
  const away = Date.now() - touchedAt > AWAY_MS
  touchedAt = Date.now()
  if (away) sayHere()
}

function tidy() {
  if (!inSight.value || !keptPush()) return
  clearSettled(sessions.value).catch((err) => console.warn("Notifications not cleared:", err))
}

/** Say every change from now on, as long as the page lives. */
function follow() {
  const tabs = useTabsStore()
  const { appMode } = useAppMode()
  sessions = computed(() => {
    if (appMode.value === "studio") return []
    const shown = [tabs.activeId, ...Object.values(tabs.tabGroups).map((group) => group.activeId)]
    return [...new Set(shown.map((id) => shownBy(tabs.byId[id])).filter(Boolean))]
  })
  watch([inSight, () => sessions.value.join("\n")], () => {
    // Coming to a page is a touch too.
    touchedAt = Date.now()
    sayHere()
    tidy()
  })
  for (const name of TOUCHES) window.addEventListener(name, touched, { passive: true })
  tidy()
}

/** `{device, front, sessions, idle}`, for the server. */
export function whereIsUser() {
  if (!sessions) effectScope(true).run(follow)
  return {
    device: keptPush()?.id || "",
    front: inSight.value,
    sessions: sessions.value,
    idle: Math.round((Date.now() - touchedAt) / 1000),
  }
}
