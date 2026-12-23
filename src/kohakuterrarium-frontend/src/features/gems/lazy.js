/** The parts of Gems other pages show, loaded after their first screen. */

import { lazyView } from "@/platform/pageVersion/lazyView"

export const GemRows = lazyView(() => import("@/features/gems/row/GemRows.vue"))
export const GemTab = lazyView(() => import("@/features/gems/page/GemTab.vue"))
export const WakeWords = lazyView(() => import("@/features/gems/diary/WakeWords.vue"))
export const GemIcon = lazyView(() => import("@/features/gems/face/GemIcon.vue"))

/** Show notifications for what the Gems tell, until the returned function is called. */
export function startGemNotices() {
  let ended = false
  let stop = null
  import("@/features/gems/notices/notices").then(
    ({ startNotices }) => ended || (stop = startNotices()),
    () => {},
  )
  return () => {
    ended = true
    stop?.()
  }
}
