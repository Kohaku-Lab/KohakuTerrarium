/** The session screen, which loads after the first screen. */

import { TouchSession } from "@/features/session/lazyTouch"
import { isTouch } from "@/platform/pageVersion/lazyTouch"
import { loadView } from "@/platform/pageVersion/lazyView"

/** The session screen, on a touch screen together with its touch form. */
export async function loadSessionShell() {
  const [shell] = await Promise.all([
    import("@/features/session/SessionShellV2.vue"),
    isTouch() ? loadView(TouchSession) : null,
  ])
  return shell
}
