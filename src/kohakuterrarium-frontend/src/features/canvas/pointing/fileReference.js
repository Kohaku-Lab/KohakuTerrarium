/**
 * A file, or lines of it, as a part of a message: the other kind of thing the
 * user points at (`pointing.js` has the pearls). The part keeps what stood in
 * the lines, so that they are found again after the file changed. Pure functions.
 */

import { POINTING_MIME } from "@/features/canvas/pointing/pointing"

const MAX_QUOTED = 4000

const nameOf = (path) => path.slice(Math.max(path.lastIndexOf("/"), path.lastIndexOf("\\")) + 1)
const linesOf = (text) => String(text ?? "").split(/\r\n|\r|\n/)

/** `path`, `path:13` or `path:13-15`. */
export function placeName(path, lines) {
  if (!lines) return path
  const [from, to] = lines
  return from === to ? `${path}:${from}` : `${path}:${from}-${to}`
}

/** What stands in the lines `from` to `to`, read with `lineAt(number)`: `{text, cut}`, whole lines as far as they fit. */
export function quoteLines(lineAt, from, to) {
  const lines = []
  let size = 0
  for (let n = from; n <= to; n++) {
    const line = lineAt(n) ?? ""
    size += line.length + 1
    if (size > MAX_QUOTED)
      return { text: lines.length ? lines.join("\n") : line.slice(0, MAX_QUOTED), cut: true }
    lines.push(line)
  }
  return { text: lines.join("\n"), cut: false }
}

/** `quoteLines` for a text that is there as a whole. */
export function quoteText(text, from, to) {
  const lines = linesOf(text)
  return quoteLines((n) => lines[n - 1], from, to)
}

/**
 * The attachment of a draft that points at a file: `{path, machine, lines, text,
 * cut, diff, unsaved}`. Without `lines` and `text` it is the whole file; `diff`
 * says that `text` is a change, with a sign before each line.
 */
export function fileAttachment({ path, machine, lines, text, cut, diff, unsaved }) {
  const place = {
    ...(lines ? { lines } : {}),
    ...(text ? { text } : {}),
    ...(cut ? { cut: true } : {}),
    ...(diff ? { diff: true } : {}),
  }
  const content = JSON.stringify({
    target: "file",
    path,
    ...(machine ? { machine } : {}),
    ...(unsaved ? { unsaved: true } : {}),
    ...(Object.keys(place).length ? { place } : {}),
  })
  const name = placeName(nameOf(path), lines)
  return {
    id: `pointing_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`,
    name,
    kind: "pointing",
    existingPart: { type: "file", file: { name, mime: POINTING_MIME, content, path: null } },
  }
}

/** Add a label to the ref `attachments`, unless it points at the same place as one that is there. */
export function addReference(attachments, added) {
  const contentOf = (one) => one.existingPart?.file?.content
  if (!attachments.value.some((one) => contentOf(one) === contentOf(added)))
    attachments.value = [...attachments.value, added]
}

/** `{path, machine, place}` of a part that points at a file; null for any other. */
export function pointedFile(part) {
  try {
    const said = JSON.parse(part.file.content)
    if (said.target !== "file" || !said.path || typeof said.path !== "string") return null
    const place = said.place && typeof said.place === "object" ? said.place : null
    const { lines } = place || {}
    const known = Array.isArray(lines) && lines.length === 2 && lines.every(Number.isInteger)
    return {
      path: said.path,
      machine: said.machine || "",
      place: place && { ...place, lines: known ? lines : null },
    }
  } catch {
    return null
  }
}

/** The lines of a place as they are in the file, without what a change removed. */
function linesInFile({ text, diff }) {
  if (!text) return []
  const lines = linesOf(text)
  if (!diff) return lines.map((line) => line.trim())
  return lines.filter((line) => !line.startsWith("-")).map((line) => line.slice(1).trim())
}

/**
 * Where the lines of `place` are in `content` now: `{from, to}`, the nearest ones
 * when they moved, or null when what stood there is gone.
 */
export function findPlace(content, place) {
  const now = linesOf(content)
  const said = linesInFile(place)
  const [from, to] = place.lines || [1, Math.max(1, said.length)]
  const within = (first) => ({ from: first, to: Math.min(now.length, first + to - from) })
  if (!said.some(Boolean)) {
    const nothingLeft = place.diff && place.text && !said.length
    return nothingLeft || from > now.length ? null : within(from)
  }
  const isHere = (first) =>
    said.every((line, i) => {
      const found = now[first - 1 + i]?.trim()
      // The last line of a cut text may be cut itself.
      return place.cut && i === said.length - 1 ? found?.startsWith(line) : found === line
    })
  if (isHere(from)) return within(from)
  let nearest = null
  for (let first = 1; first <= now.length - said.length + 1; first++) {
    if (nearest && first - from > from - nearest) break
    if (isHere(first) && (!nearest || Math.abs(first - from) < Math.abs(nearest - from)))
      nearest = first
  }
  return nearest && within(nearest)
}
