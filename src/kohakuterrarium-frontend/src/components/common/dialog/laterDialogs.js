/** The dialogs a first screen may open, which load after it. */

import DialogFrame from "@/components/common/DialogFrame.vue"
import { useShellKind } from "@/composables/useShellKind"
import { lazyView } from "@/utils/lazyView"

/** Element Plus's own dialog; use it through `LaterDialog.vue`. */
export const ElementDialog = lazyView(() => import("@/components/common/dialog/elementDialog"), {
  frame: DialogFrame,
})

/** The folder picker. A phone has a sheet for it. */
export const DirectoryPicker = lazyView(
  () => import("@/components/common/DirectoryPickerDialog.vue"),
  { prefetch: () => !useShellKind().compact.value, frame: DialogFrame },
)
