/** The sheet that chooses a folder on a touch screen, which loads when it is first opened. */

import { lazySheet } from "@/design/sheet/lazySheet"

export const FolderSheet = lazySheet(
  () => import("@/features/shell/newSession/touch/FolderSheet.vue"),
  { full: true, depth: 2 },
)
