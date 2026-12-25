/** The pages of Studio among the ids that the browser's Back moves through. */

import { setAppMode } from "@/state/tabs/useAppMode"
import { goStudio } from "@/features/studio/app/useOpenStudio"
import { STUDIO } from "@/platform/navigation/stack"

export const studioPage = (route) => STUDIO + JSON.stringify(route)

export const isStudioPage = (id) => typeof id === "string" && id.startsWith(STUDIO)

export function showStudioPage(id) {
  goStudio(JSON.parse(id.slice(STUDIO.length)))
  setAppMode("studio")
}
