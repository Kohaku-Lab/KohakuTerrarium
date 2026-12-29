/** The tab of a Gems, which draws its conversation and so stands above the session. */

import { lazyView } from "@/platform/pageVersion/lazyView"

export const GemTab = lazyView(() => import("@/features/gems/page/GemTab.vue"))
