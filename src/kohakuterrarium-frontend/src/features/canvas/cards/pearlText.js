/** Sentences about pearls and their versions, in the user's language. */

import { languageOf } from "@/features/session/model/workspace/languageOf"

const PLAIN_CHANGES = ["data", "renamed", "replaced", "updated"]

/** What one version changed, e.g. "2 changes" or "Restored version 1". */
export function changeText(change, t) {
  const kind = change?.kind || "made"
  if (kind === "edited") {
    const n = Number(change.edits)
    if (!n) return t("pearl.change.changed")
    return n === 1 ? t("pearl.change.editedOne") : t("pearl.change.edited", { n })
  }
  if (kind === "restored") {
    return change.number
      ? t("pearl.change.restored", { n: change.number })
      : t("pearl.change.restoredOld")
  }
  return t(`pearl.change.${PLAIN_CHANGES.includes(kind) ? kind : "made"}`)
}

const ICONS = {
  page: "i-carbon-application-web",
  doc: "i-carbon-document",
  code: "i-carbon-code",
  image: "i-carbon-image",
  video: "i-carbon-video",
}

export const pearlIcon = (kind) => ICONS[kind] || ICONS.page

/** The extension of a title like "rate.py", or "". */
const codeExtension = (title) => /\.([a-z]\w*)$/i.exec(title)?.[1] || ""

/** The language id of a pearl's text; that of code follows from a title like "rate.py". */
export function pearlLanguage(pearl) {
  if (pearl.kind !== "code")
    return { page: "html", doc: "markdown", image: "xml" }[pearl.kind] || "plaintext"
  const known = languageOf(pearl.title)
  return known === "plaintext" ? codeExtension(pearl.title) || known : known
}

const EXTENSIONS = {
  "text/html": "html",
  "text/markdown": "md",
  "text/plain": "txt",
  "image/jpeg": "jpg",
  "image/svg+xml": "svg",
}

/** A download name: the title made safe, with the extension of its media type. */
export function pearlFileName(title, mediaType) {
  const ext = EXTENSIONS[mediaType] || mediaType?.split("/")[1]
  const base = (title || "pearl").replace(/[\\/:*?"<>|\u0000-\u001f]/g, "_").trim() || "pearl"
  if (mediaType === "text/plain" && codeExtension(base)) return base
  if (!ext || base.toLowerCase().endsWith(`.${ext}`)) return base
  if (ext === "jpg" && /\.jpeg$/i.test(base)) return base
  return `${base}.${ext}`
}
