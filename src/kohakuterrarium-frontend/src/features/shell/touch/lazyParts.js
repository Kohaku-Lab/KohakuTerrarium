/** The touch screens, which no desktop loads for its first screen: a phone or a tablet does before it draws, and a window that becomes one then. */

import { lazyTouch } from "@/platform/pageVersion/lazyTouch"

const firstPart = (name) =>
  lazyTouch(async () => ({ default: (await import("@/features/shell/touch/touchScreen"))[name] }), {
    early: true,
  })

export const TouchShell = firstPart("TouchShell")
export const LabTouch = firstPart("LabTouch")
/** Every project, behind a row of the first page. */
export const RailProjects = lazyTouch(
  () => import("@/features/shell/rail/projects/RailProjects.vue"),
)
