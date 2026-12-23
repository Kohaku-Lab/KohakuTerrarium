/** Names, icons and errors of the files a composer takes. */

import { pointedFile } from "@/features/canvas/pointing/fileReference"
import { formatBytes } from "@/features/chat/composer/chatAttachments"

/** What to tell the user about a file that was not taken. */
export function attachmentErrorText(error, t) {
  if (error.code === "too-large")
    return t("chat.attachmentTooLarge", {
      name: error.name,
      size: formatBytes(error.size),
      limit: formatBytes(error.limit),
    })
  if (error.code === "not-image") return t("chat.attachmentNotImage", { name: error.name })
  return error.error?.message || String(error.error || error.code)
}

/** Pasted clipboard blobs arrive as "image.png" / "blob"; give them a timestamped name. */
export function namePastedFile(file, kind, source) {
  if (source !== "paste" || (file.name && file.name !== "image.png" && file.name !== "blob"))
    return file
  const k = kind || ((file.type || "").startsWith("image/") ? "image" : "file")
  const ts = new Date().toISOString().replace(/[:.]/g, "-").replace(/T/, "_").replace(/Z$/, "")
  const ext = (file.type.split("/")[1] || (k === "image" ? "png" : "bin")).split("+")[0]
  try {
    return new File([file], `${k === "image" ? "pasted-image" : "pasted-file"}-${ts}.${ext}`, {
      type: file.type,
      lastModified: file.lastModified,
    })
  } catch {
    return file
  }
}

const ICONS = {
  image: "i-carbon-image text-iolite dark:text-iolite-light",
  pointing: "i-carbon-touch-1 text-iolite dark:text-iolite-light",
}

/** The icon classes of an attachment in the draft. */
export function attachmentIcon({ kind, existingPart }) {
  if (pointedFile(existingPart)) return "i-carbon-code text-iolite dark:text-iolite-light"
  return ICONS[kind] || "i-carbon-document text-aquamarine"
}
