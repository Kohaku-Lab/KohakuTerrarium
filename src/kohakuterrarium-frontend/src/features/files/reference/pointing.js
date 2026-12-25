/**
 * What the user points at on the canvas, as a part of a message.
 *
 * It is a file part of its own type whose content names the pearl, the version
 * and the place. The name is what people see; the server writes from the content
 * what the model reads (`core/incoming/pointing.py`).
 */

import { POINTING_MIME } from "@/state/message/answered"

export { POINTING_MIME }

const AREA_OF = ["canvas", "img", "video", "page"]
const MAX_LABEL = 40

const words = (value, limit) =>
  (typeof value === "string" ? value : "").replace(/\s+/g, " ").trim().slice(0, limit)
const isShare = (value) => typeof value === "number" && value >= 0 && value <= 1

/** The place a pearl reports, reduced to what a place can hold; null when nothing is left. */
export function readPlace(raw) {
  if (!raw || typeof raw !== "object") return null
  const place = {}
  const element = words(raw.element, 300)
  const text = words(raw.text, 800)
  if (element) place.element = element
  if (text) place.text = text
  if (Array.isArray(raw.box) && raw.box.length === 4 && raw.box.every(isShare)) {
    place.box = [...raw.box]
    place.of = AREA_OF.includes(raw.of) ? raw.of : "page"
  }
  return Object.keys(place).length ? { place, label: words(raw.label, MAX_LABEL) } : null
}

/** The place of the lines `from` to `to` of `text`. */
export function linesPlace(text, { from, to }) {
  const said = text.split("\n").slice(from - 1, to)
  return { place: { lines: [from, to], text: words(said.join("\n"), 800) }, label: "" }
}

function placeName({ place, label }, t) {
  if (place.lines) {
    const [from, to] = place.lines
    return from === to ? t("pearl.point.line", { n: from }) : t("pearl.point.lines", { from, to })
  }
  return label || t("pearl.point.area")
}

/** The attachment of a draft that points at `found` (from `readPlace` or `linesPlace`) in a version. */
export function pointingAttachment(pearl, version, found, t) {
  const title = version.title || pearl.title
  const name = `${title} · ${placeName(found, t)}`
  const content = JSON.stringify({
    pearl_id: pearl.pearl_id,
    title,
    kind: pearl.kind,
    version: version.number,
    place: found.place,
  })
  return {
    id: `pointing_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`,
    name,
    kind: "pointing",
    pearlKey: pearl.key,
    existingPart: { type: "file", file: { name, mime: POINTING_MIME, content, path: null } },
  }
}

/** Whether a part of a message points at a place. */
export const isPointing = (part) => part?.type === "file" && part.file?.mime === POINTING_MIME

/** The pearl and version number a part points at; null when it cannot be read. */
export function pointedPearl(part) {
  try {
    const { pearl_id: id, version } = JSON.parse(part.file.content)
    return typeof id === "string" && id ? { id, number: version } : null
  } catch {
    return null
  }
}
