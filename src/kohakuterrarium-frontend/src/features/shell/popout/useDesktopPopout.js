import { onBeforeUnmount, onMounted, watch } from "vue"

import { useInstancesStore } from "@/features/shell/store/instances"
import { usePaletteStore } from "@/features/shell/palette/palette"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useSplitDrag } from "@/features/shell/tabs/strip/useSplitDrag"
import { openSessionScope } from "@/features/attention/attentionNavigation"
import { popoutWindowsSupported } from "@/platform/desktop/hostBridge"
import { useI18n } from "@/platform/i18n/i18n"
import {
  POPOUT_HOVER_EVENT,
  POPOUT_RELEASE_EVENT,
  POPOUT_RETURN_EVENT,
  popOutSession,
} from "@/features/shell/popout/popout"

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
 * The command is registered again only when its label changes: a registration that
 * read the command list in its effect would retrigger the palette's others.
 */
export function useDesktopPopout() {
  if (!popoutWindowsSupported()) return
  const palette = usePaletteStore()
  const { t } = useI18n()
  watch(
    () => t("shell.popout.command"),
    (label) =>
      palette.register({
        id: POPOUT_COMMAND_ID,
        label,
        icon: "i-carbon-launch",
        keywords: "session pop out detach window separate",
        handler: () => void popOutFocusedSession(),
      }),
    { immediate: true },
  )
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
