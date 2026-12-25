/** What was used since the last visit, which the Lab shows once KT has answered: it loads after the first screen. */

import { lazyView } from "@/platform/pageVersion/lazyView"

export const LabCostLine = lazyView(() => import("@/features/lab/cost/LabCostLine.vue"), {
  early: true,
  quiet: true,
})
