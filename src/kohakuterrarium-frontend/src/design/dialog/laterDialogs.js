/** The dialogs a first screen may open, which load after it. */

import DialogFrame from "@/design/DialogFrame.vue"
import { useShellKind } from "@/platform/device/useShellKind"
import { lazyView } from "@/platform/pageVersion/lazyView"

/** Element Plus's own dialog; use it through `LaterDialog.vue`. */
export const ElementDialog = lazyView(() => import("@/design/dialog/elementDialog"), {
  frame: DialogFrame,
})

/** The folder picker. A phone has a sheet for it. */
export const DirectoryPicker = lazyView(
  () => import("@/design/folders/DirectoryPickerDialog.vue"),
  { prefetch: () => !useShellKind().compact.value, frame: DialogFrame },
)
