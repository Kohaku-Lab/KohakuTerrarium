/** The parts of Symbionts other pages show, loaded after their first screen. */

import { lazyView } from "@/utils/lazyView"

export const SymbiontRows = lazyView(() => import("@/features/symbionts/row/SymbiontRows.vue"))
export const SymbiontTab = lazyView(() => import("@/features/symbionts/page/SymbiontTab.vue"))
