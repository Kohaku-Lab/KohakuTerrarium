/** The sheet of a new session on a touch screen, which loads after the first screen. */

import { lazySheet } from "@/design/sheet/lazySheet"

export const NewSessionSheet = lazySheet(
  () => import("@/features/newSession/touch/NewSessionSheet.vue"),
)
