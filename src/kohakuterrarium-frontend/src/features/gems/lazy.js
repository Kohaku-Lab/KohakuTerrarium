/** The parts of Gems other pages show, loaded after their first screen. */

import { lazyView } from "@/platform/pageVersion/lazyView"

export const GemRows = lazyView(() => import("@/features/gems/row/GemRows.vue"))
export const GemTab = lazyView(() => import("@/features/gems/page/GemTab.vue"))
export const WakeWords = lazyView(() => import("@/features/gems/diary/WakeWords.vue"))
export const GemIcon = lazyView(() => import("@/features/gems/face/GemIcon.vue"))

/** Notify of what the Gems tell and keep the app for them, until the returned function is called. */
export function startGems() {
  let ended = false
  let stops = []
  Promise.all([
    import("@/features/gems/notices/notices"),
    import("@/features/gems/stay/keepApp"),
  ]).then(
    ([{ startNotices }, { startKeepingApp }]) =>
      ended || (stops = [startNotices(), startKeepingApp()]),
    () => {},
  )
  return () => {
    ended = true
    for (const stop of stops) stop()
  }
}
