/** The touch screens, which no desktop loads for its first screen: a phone or a tablet does before it draws, and a window that becomes one then. */

import { useShellKind } from "@/composables/useShellKind"
import { lazyView, loadView } from "@/utils/lazyView"

const isTouch = () => useShellKind().compact.value
const lazyPart = (loader) => lazyView(loader, { prefetch: isTouch })

export const TouchShell = lazyPart(() => import("@/components/shell/touch/TouchShell.vue"))
export const LabTouch = lazyPart(() => import("@/components/lab/touch/LabTouch.vue"))
export const FolderSheet = lazyPart(
  () => import("@/components/shell/newSession/touch/FolderSheet.vue"),
)
export const NewSessionSheet = lazyPart(
  () => import("@/components/shell/newSession/touch/NewSessionSheet.vue"),
)
/** A question that is no tool approval, in its usual form. */
export const UIEventBlock = lazyPart(() => import("@/components/chat/UIEventBlock.vue"))

/** Load what the first touch screen draws; nothing on a desktop. */
export async function loadFirstTouchScreen() {
  if (isTouch()) await Promise.all([TouchShell, LabTouch].map(loadView))
}
