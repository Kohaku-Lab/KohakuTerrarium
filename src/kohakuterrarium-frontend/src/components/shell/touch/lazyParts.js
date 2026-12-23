/** The touch screens, which no desktop loads for its first screen: a phone or a tablet does before it draws, and a window that becomes one then. */

import AppSheet from "@/components/common/sheet/AppSheet.vue"
import { useShellKind } from "@/composables/useShellKind"
import { lazyView, loadView } from "@/utils/lazyView"

const isTouch = () => useShellKind().compact.value
const lazyPart = (loader) => lazyView(loader, { prefetch: isTouch })
const lazySheet = (loader, frameProps) =>
  lazyView(loader, { prefetch: isTouch, frame: AppSheet, frameProps })

export const TouchShell = lazyPart(() => import("@/components/shell/touch/TouchShell.vue"))
export const LabTouch = lazyPart(() => import("@/components/lab/touch/LabTouch.vue"))
export const FolderSheet = lazySheet(
  () => import("@/components/shell/newSession/touch/FolderSheet.vue"),
  { full: true, depth: 2 },
)
export const NewSessionSheet = lazySheet(
  () => import("@/components/shell/newSession/touch/NewSessionSheet.vue"),
)
export const TouchSession = lazyPart(() => import("@/components/session-v2/touch/TouchSession.vue"))
/** A question that is no tool approval, in its usual form. */
export const UIEventBlock = lazyPart(() => import("@/components/chat/UIEventBlock.vue"))

/** The session screen, on a touch screen together with its touch form. */
export async function loadSessionShell() {
  const [shell] = await Promise.all([
    import("@/components/session-v2/SessionShellV2.vue"),
    isTouch() ? loadView(TouchSession) : null,
  ])
  return shell
}

/** Load what the first touch screen draws; nothing on a desktop. */
export async function loadFirstTouchScreen() {
  if (isTouch()) await Promise.all([TouchShell, LabTouch].map(loadView))
}
