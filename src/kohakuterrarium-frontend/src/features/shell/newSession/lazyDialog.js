/** The New session dialog, which loads after the first screen. */

import DialogFrame from "@/design/DialogFrame.vue"
import { useShellKind } from "@/platform/device/useShellKind"
import { lazyView } from "@/platform/pageVersion/lazyView"

export const NewSessionDialog = lazyView(
  () => import("@/features/shell/newSession/NewSessionDialog.vue"),
  { prefetch: () => !useShellKind().compact.value, frame: DialogFrame },
)
