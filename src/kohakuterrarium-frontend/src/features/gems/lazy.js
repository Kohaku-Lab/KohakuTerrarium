/** The parts of Gems other pages show, loaded after their first screen. */

import { lazyView } from "@/utils/lazyView"

export const GemRows = lazyView(() => import("@/features/gems/row/GemRows.vue"))
export const GemTab = lazyView(() => import("@/features/gems/page/GemTab.vue"))
