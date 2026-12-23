/** The touch screens, which no desktop loads for its first screen: a phone or a tablet does before it draws, and a window that becomes one then. */

import AppSheet from "@/design/sheet/AppSheet.vue"
import { useShellKind } from "@/platform/device/useShellKind"
import { lazyView, loadView } from "@/platform/pageVersion/lazyView"

const isTouch = () => useShellKind().compact.value
const lazyPart = (loader) => lazyView(loader, { prefetch: isTouch })
const firstPart = (loader) => lazyView(loader, { prefetch: isTouch, early: true })
const lazySheet = (loader, frameProps) =>
  lazyView(loader, { prefetch: isTouch, frame: AppSheet, frameProps })

export const TouchShell = firstPart(() => import("@/features/shell/touch/TouchShell.vue"))
export const LabTouch = firstPart(() => import("@/features/lab/touch/LabTouch.vue"))
export const FolderSheet = lazySheet(
  () => import("@/features/shell/newSession/touch/FolderSheet.vue"),
  { full: true, depth: 2 },
)
export const NewSessionSheet = lazySheet(
  () => import("@/features/shell/newSession/touch/NewSessionSheet.vue"),
)
export const TouchSession = lazyPart(() => import("@/features/session/touch/TouchSession.vue"))
/** A question that is no tool approval, in its usual form. */
export const UIEventBlock = lazyPart(() => import("@/features/chat/message/UIEventBlock.vue"))

/** The session screen, on a touch screen together with its touch form. */
export async function loadSessionShell() {
  const [shell] = await Promise.all([
    import("@/features/session/SessionShellV2.vue"),
    isTouch() ? loadView(TouchSession) : null,
  ])
  return shell
}

/** Load what the first touch screen draws; nothing on a desktop. */
export async function loadFirstTouchScreen() {
  if (isTouch()) await Promise.all([TouchShell, LabTouch].map(loadView))
}
