/** The sheets of a new session on a touch screen, which load after the first screen. */

import { lazySheet } from "@/design/sheet/lazySheet"

export const FolderSheet = lazySheet(
  () => import("@/features/shell/newSession/touch/FolderSheet.vue"),
  { full: true, depth: 2 },
)
export const NewSessionSheet = lazySheet(
  () => import("@/features/shell/newSession/touch/NewSessionSheet.vue"),
)
