/** The desktop screens, which no phone loads: a desktop does before it draws, and a narrow window on one while idle, for when it grows, unless the user chose its layout. */

import { LabTouch, TouchShell } from "@/features/shell/touch/lazyParts"
import { useShellKind } from "@/platform/device/useShellKind"
import { lazyView, loadView } from "@/platform/pageVersion/lazyView"

const mayGrow = () => {
  const { byFinger, compact, override } = useShellKind()
  return !compact.value || (!byFinger.value && override.value === "auto")
}
const firstPart = (name) =>
  lazyView(
    async () => ({ default: (await import("@/features/shell/macro/desktopScreen"))[name] }),
    { prefetch: mayGrow, early: true },
  )

export const DesktopShell = firstPart("DesktopShell")
export const LabDesktop = firstPart("LabDesktop")

/** Load what the first screen of this device draws. */
export async function loadFirstScreen() {
  const touch = useShellKind().compact.value
  await Promise.all((touch ? [TouchShell, LabTouch] : [DesktopShell, LabDesktop]).map(loadView))
}
