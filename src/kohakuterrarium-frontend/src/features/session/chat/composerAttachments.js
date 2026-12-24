/** The icons of what a draft carries. */

import { pointedFile } from "@/features/canvas/pointing/fileReference"

const ICONS = {
  image: "i-carbon-image text-iolite dark:text-iolite-light",
  pointing: "i-carbon-touch-1 text-iolite dark:text-iolite-light",
}

/** The icon classes of an attachment in the draft. */
export function attachmentIcon({ kind, existingPart }) {
  if (pointedFile(existingPart)) return "i-carbon-code text-iolite dark:text-iolite-light"
  return ICONS[kind] || "i-carbon-document text-aquamarine"
}
