/** A picture on the page: which element is one, its bytes and the name of its file. */

import { pearlFileName } from "@/features/canvas/cards/pearlText"
import { isImageUrl } from "@/platform/links/externalLinks"

function drawn(element) {
  const canvas = document.createElement("canvas")
  canvas.width = element.naturalWidth || element.width
  canvas.height = element.naturalHeight || element.height
  canvas.getContext("2d").drawImage(element, 0, 0)
  return new Promise((resolve, reject) =>
    canvas.toBlob((png) => (png ? resolve(png) : reject(new Error("no picture"))), "image/png"),
  )
}

/** The file of the picture `element` shows; a PNG of what it draws where the file cannot be read. */
export async function pictureBytes(element) {
  if (element.tagName === "CANVAS") return drawn(element)
  try {
    const response = await fetch(element.currentSrc || element.src)
    if (!response.ok) throw new Error(String(response.status))
    const blob = await response.blob()
    return blob.type.startsWith("image/") ? blob : new Blob([blob], { type: "image/png" })
  } catch {
    return drawn(element)
  }
}

function fileOf(address) {
  if (!address || /^(?:blob|data):/i.test(address) || !isImageUrl(address)) return ""
  try {
    return decodeURIComponent(new URL(address, window.location.href).pathname.split("/").pop())
  } catch {
    return ""
  }
}

/** A file name for `element` saved as `type`: that of its file, else its description. */
export function pictureName(element, type) {
  const { mediaSrc, ktPicture } = element.dataset
  const name = fileOf(mediaSrc) || fileOf(element.src) || element.alt || ktPicture || "picture"
  return pearlFileName(name.slice(0, 100), type)
}

/** The bytes of `blob` in base64. */
export function base64Of(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result).split(",")[1] || "")
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(blob)
  })
}
