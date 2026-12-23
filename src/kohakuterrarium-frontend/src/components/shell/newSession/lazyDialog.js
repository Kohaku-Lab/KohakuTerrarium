/** The new-session dialog, which no first screen draws. */
import { lazyView } from "@/utils/lazyView"

export const NewSessionDialog = lazyView(
  () => import("@/components/shell/newSession/NewSessionDialog.vue"),
)
