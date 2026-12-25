/** The session screen, which loads after the first screen. */

import { TouchSession } from "@/features/session/lazyTouch"
import { isTouch } from "@/platform/pageVersion/lazyTouch"
import { alsoAhead, loadView } from "@/platform/pageVersion/lazyView"

// So that the first code and the first formula of an answer are drawn at once.
alsoAhead(() => import("@/features/chat/markdown/codeHighlight").then((code) => code.loadCommon()))
alsoAhead(() => import("@/features/chat/markdown/math").then((math) => math.loadMath()))

/** The session screen, on a touch screen together with its touch form. */
export async function loadSessionShell() {
  const [shell] = await Promise.all([
    import("@/features/session/SessionShellV2.vue"),
    isTouch() ? loadView(TouchSession) : null,
  ])
  return shell
}
