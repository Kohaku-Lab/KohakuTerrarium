/** The parts of Symbionts other pages show, loaded after their first screen. */

import { lazyView } from "@/platform/pageVersion/lazyView"

export const SymbiontRows = lazyView(() => import("@/features/symbionts/row/SymbiontRows.vue"), {
  early: true,
  beside: true,
  quiet: true,
})
export const SymbiontTab = lazyView(() => import("@/features/symbionts/page/SymbiontTab.vue"))
