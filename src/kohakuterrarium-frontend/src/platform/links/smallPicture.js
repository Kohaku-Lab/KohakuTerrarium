/**
 * Pictures of a session are the files that were made, often some thousand points wide. A
 * phone is sent one that fills its screen; the whole one comes when it is opened or saved.
 */

import { useShellKind } from "@/platform/device/useShellKind"

const KEPT = /^[^?#]*\/api\/sessions\/[^/?#]+\/artifacts\/[^?#]+\.(?:png|jpe?g|webp)$/i
const SMALL = "?small=true"

/** The address of the picture as large as this screen can show it. */
export function screenPicture(url) {
  if (typeof url !== "string" || !KEPT.test(url)) return url
  const { kind, columns } = useShellKind()
  return kind.value === "touch" && columns.value === 1 ? url + SMALL : url
}

/** The address of the whole picture that `url` shows. */
export const wholePicture = (url) => (url?.endsWith?.(SMALL) ? url.slice(0, -SMALL.length) : url)
