/** The touch screens, which no desktop loads for its first screen: a phone or a tablet does before it draws, and a window that becomes one then. */

import AppSheet from "@/design/sheet/AppSheet.vue"
import { useShellKind } from "@/platform/device/useShellKind"
import { lazyView, loadView } from "@/platform/pageVersion/lazyView"

const isTouch = () => useShellKind().compact.value
const lazyPart = (loader) => lazyView(loader, { prefetch: isTouch })
const firstPart = (name) =>
  lazyView(async () => ({ default: (await import("@/features/shell/touch/touchScreen"))[name] }), {
    prefetch: isTouch,
    early: true,
  })
const lazySheet = (loader, frameProps) =>
  lazyView(loader, { prefetch: isTouch, frame: AppSheet, frameProps })

export const TouchShell = firstPart("TouchShell")
export const LabTouch = firstPart("LabTouch")
export const FolderSheet = lazySheet(
  () => import("@/features/shell/newSession/touch/FolderSheet.vue"),
  { full: true, depth: 2 },
)
export const NewSessionSheet = lazySheet(
  () => import("@/features/shell/newSession/touch/NewSessionSheet.vue"),
)
export const TouchSession = lazyPart(() => import("@/features/session/touch/TouchSession.vue"))
/** Every project, behind a row of the first page. */
export const RailProjects = lazyPart(() => import("@/features/shell/rail/RailProjects.vue"))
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
