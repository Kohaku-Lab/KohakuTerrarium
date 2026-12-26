/** Saving a file of the page. */

import { wholePicture } from "@/platform/links/smallPicture"

/** The name of the file at `url`. */
export function fileName(url) {
  if (/^(?:data|blob):/i.test(url)) return "image"
  try {
    const path = new URL(url, window.location.href).pathname
    return decodeURIComponent(path.split("/").pop() || "") || "image"
  } catch {
    return "image"
  }
}

/** Download `url` through the page itself, with `<a download>` semantics. */
export function downloadUrl(url, name = fileName(url)) {
  const anchor = document.createElement("a")
  anchor.href = wholePicture(url)
  anchor.download = name
  anchor.rel = "noopener"
  anchor.style.display = "none"
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
}
