/** The search of the shell, loaded after the first screen. */

import { lazyView } from "@/platform/pageVersion/lazyView"

export const FindDialog = lazyView(() => import("@/features/shell/palette/find/FindDialog.vue"), {
  quiet: true,
})
