/** Sentences about pearls and their versions, in the user's language. */

const PLAIN_CHANGES = ["data", "replaced", "updated"]

/** What one version changed, e.g. "2 changes" or "Restored version 1". */
export function changeText(change, t) {
  const kind = change?.kind || "made"
  if (kind === "edited") {
    const n = Number(change.edits) || 1
    return n === 1 ? t("pearl.change.editedOne") : t("pearl.change.edited", { n })
  }
  if (kind === "restored") {
    return change.number
      ? t("pearl.change.restored", { n: change.number })
      : t("pearl.change.restoredOld")
  }
  return t(`pearl.change.${PLAIN_CHANGES.includes(kind) ? kind : "made"}`)
}

const ICONS = { page: "i-carbon-application-web", image: "i-carbon-image" }

export const pearlIcon = (kind) => ICONS[kind] || ICONS.page

/** A download name: the title made safe, with the extension of its media type. */
export function pearlFileName(title, mediaType) {
  const ext = { "text/html": "html", "image/jpeg": "jpg" }[mediaType] || mediaType?.split("/")[1]
  const base = (title || "pearl").replace(/[\\/:*?"<>|\u0000-\u001f]/g, "_").trim() || "pearl"
  if (!ext || base.toLowerCase().endsWith(`.${ext}`)) return base
  if (ext === "jpg" && /\.jpeg$/i.test(base)) return base
  return `${base}.${ext}`
}
