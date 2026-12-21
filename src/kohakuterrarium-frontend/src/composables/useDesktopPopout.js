import { onBeforeUnmount, onMounted } from "vue"

import { useInstancesStore } from "@/stores/instances"
import { usePaletteStore } from "@/stores/palette"
import { useTabsStore } from "@/stores/tabs"
import { useSplitDrag } from "@/composables/useSplitDrag"
import { openSessionScope } from "@/utils/attentionNavigation"
import { popoutWindowsSupported } from "@/utils/hostBridge"
import {
  POPOUT_HOVER_EVENT,
  POPOUT_RELEASE_EVENT,
  POPOUT_RETURN_EVENT,
  popOutSession,
} from "@/utils/popout"

export const POPOUT_COMMAND_ID = "session:pop-out"

function sessionTitle(scope) {
  const instances = useInstancesStore()
  const match = (it) => it && (it.id === scope || it.graph_id === scope)
  const instance = match(instances.current) ? instances.current : instances.list.find(match)
  return instance?.session_name || instance?.config_name || ""
}

/** The session shown in the focused tab, as ``{ scope, title }``, or ``null`` when it is not a session. */
export function focusedSession() {
  const tabs = useTabsStore()
  const activeId = tabs.focusedGroup?.activeId
  const tab = activeId ? tabs.byId[activeId] : null
  if (tab?.kind !== "attach" || !tab.target) return null
  return { scope: tab.target, title: sessionTitle(tab.target) }
}

/** Pop the focused session out into its own window. Resolves ``false`` when there is nothing to pop out. */
export async function popOutFocusedSession() {
  const session = focusedSession()
  if (!session) return false
  return popOutSession(session.scope, session.title)
}

/** Show a listed session in a window of its own and leave it open here. */
export function popOutInstance(instance, position = null) {
  const scope = instance?.graph_id || instance?.id
  if (!scope) return Promise.resolve(false)
  return popOutSession(scope, instance.session_name || instance.config_name || "", position)
}

/** Move a session tab into a window of its own: the window opens first, then the tab closes. */
export async function moveTabToWindow(tab, position = null) {
  if (tab?.kind !== "attach" || !tab.target) return false
  const opened = await popOutSession(tab.target, sessionTitle(tab.target), position)
  if (opened) useTabsStore().closeTab(tab.id)
  return opened
}

/**
 * Offer "pop out" in the command palette where the shell can open session windows,
 * show a session again when its window hands it back, and follow a session window
 * dragged over the main window's tab strips.
 * Registered once and not from an effect: the palette's other registrations run in
 * effects that read the command list, and two such effects would retrigger each other.
 */
export function useDesktopPopout() {
  if (!popoutWindowsSupported()) return
  usePaletteStore().register({
    id: POPOUT_COMMAND_ID,
    label: "Session: pop out into its own window",
    icon: "i-carbon-launch",
    keywords: "detach window separate",
    handler: () => void popOutFocusedSession(),
  })
  const drag = useSplitDrag()
  const onReturn = (event) => {
    drag.onPopoutReturn(event.detail?.scope)
    openSessionScope(event.detail?.scope)
  }
  const onHover = (event) => drag.onPopoutHover(event.detail)
  const onRelease = (event) => drag.onPopoutRelease(event.detail)
  onMounted(() => {
    window.addEventListener(POPOUT_RETURN_EVENT, onReturn)
    window.addEventListener(POPOUT_HOVER_EVENT, onHover)
    window.addEventListener(POPOUT_RELEASE_EVENT, onRelease)
  })
  onBeforeUnmount(() => {
    window.removeEventListener(POPOUT_RETURN_EVENT, onReturn)
    window.removeEventListener(POPOUT_HOVER_EVENT, onHover)
    window.removeEventListener(POPOUT_RELEASE_EVENT, onRelease)
  })
}
