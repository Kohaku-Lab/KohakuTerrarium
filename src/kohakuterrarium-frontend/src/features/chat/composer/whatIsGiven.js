/**
 * What the model will not get of the files of a message, told before it is sent.
 *
 * `rules` come from the server with the model of a creature (`given_rules`):
 * `pictures`, `sound`, `video`, `frames`, `converts`, `whole_text`, `lines`, `line_chars` and
 * `read_bytes`. What they do not say is not told.
 */

import { asPicture, MAX_IMAGE_BYTES, messageRoom, PICTURE_TYPES } from "./chatAttachments.js"

const SAMPLE_BYTES = 8192
const RECORDING = /^(video|audio)\//
// Sounds that a server without a converter plays too.
const PLAIN_SOUND = /^audio\/(mpeg|mp3|wav|x-wav|wave|vnd\.wave)$/

function notPlayed(type, rules) {
  if (!rules.converts && (rules.converts === undefined || !PLAIN_SOUND.test(type))) return "content"
  if (type.startsWith("audio/")) return rules.sound ? "" : "sound"
  if (rules.video) return ""
  return rules.frames ? "frames" : "video"
}

async function isText(file) {
  const bytes = new Uint8Array(await file.slice(0, SAMPLE_BYTES).arrayBuffer())
  const [first, second] = bytes
  const isUtf16 = (first === 0xff && second === 0xfe) || (first === 0xfe && second === 0xff)
  return isUtf16 || !bytes.includes(0)
}

async function isWhole(file, rules) {
  if (file.size > rules.whole_text) return false
  const lines = (await file.text()).trimEnd().split("\n")
  return lines.length <= rules.lines && lines.every((line) => line.length <= rules.line_chars)
}

/** `picture`, `sound`, `frames` (pictures from a video), `video`, `pages`, `rest`, `content`, or "" when it gets all of `file`. */
export async function whatIsMissing(file, rules = {}) {
  const type = file.type || ""
  if (PICTURE_TYPES.includes(type) || (type.startsWith("image/") && (await asPicture(file))))
    return rules.pictures === false ? "picture" : ""
  if (RECORDING.test(type)) return notPlayed(type, rules)
  if (rules.read_bytes && file.size > rules.read_bytes) return "content"
  if (type === "application/pdf") return "pages"
  if (!(await isText(file))) return "content"
  return !rules.lines || (await isWhole(file, rules)) ? "" : "rest"
}

/** The files a message does not carry itself; a picture is made as small as it must be. */
function leftOver(files) {
  const room = messageRoom()
  return files.filter((file) => {
    const isPicture = PICTURE_TYPES.includes(file.type)
    return !room.take(isPicture ? Math.min(file.size, room.left(), MAX_IMAGE_BYTES) : file.size)
  })
}

/**
 * What to say of `attachments`: `[{ missing, names }]`, each kind once. Of the
 * files a message has no room for, those of a creature (`saves`) are `saved`, others `noRoom`.
 */
export async function givenNotes(attachments, rules, { saves = true } = {}) {
  const files = attachments.map((one) => one.file).filter(Boolean)
  const found = new Map()
  const add = (missing, name) => found.set(missing, [...(found.get(missing) || []), name])
  const left = leftOver(files)
  for (const file of files) {
    const missing = await whatIsMissing(file, rules)
    const noRoom = left.includes(file)
    // That it is saved says already that the creature opens it itself.
    if (missing && !(noRoom && missing === "content")) add(missing, file.name)
    if (noRoom) add(saves ? "saved" : "noRoom", file.name)
  }
  return [...found].map(([missing, names]) => ({ missing, names }))
}
