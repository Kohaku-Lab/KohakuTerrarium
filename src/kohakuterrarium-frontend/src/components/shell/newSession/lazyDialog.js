/** The New session dialog, which loads after the first screen. */

import DialogFrame from "@/components/common/DialogFrame.vue"
import { useShellKind } from "@/composables/useShellKind"
import { lazyView } from "@/utils/lazyView"

export const NewSessionDialog = lazyView(
  () => import("@/components/shell/newSession/NewSessionDialog.vue"),
  { prefetch: () => !useShellKind().compact.value, frame: DialogFrame },
)
