/**
 * What the model will not get of the files of a message, told before it is sent.
 *
 * `rules` come from the server with the model of a creature (`given_rules`):
 * `pictures`, `sound`, `video`, `frames`, `converts`, `converter_mb`, `formats`, `played_bytes`,
 * `whole_text`, `lines`, `line_chars`, `read_bytes`, `opens` and `fits`. What they do not say is
 * not told.
 */

import { asPicture, MAX_IMAGE_BYTES, messageRoom, PICTURE_TYPES } from "./chatAttachments.js"
import { fits, lengthOf, playTime } from "./fitting.js"

const SAMPLE_BYTES = 8192
const RECORDING = /^(video|audio)\//
// A recording that is longer by less than this is played as a whole.
const SPARE_SECONDS = 0.5
// Of a PDF with more pages the creature picks some itself.
const PAGES = 20
// What goes to a model as it is, where nothing converts: these sounds, those of the
// `formats` it takes, and these videos to one that watches.
const PLAIN_SOUND = /^audio\/(mpeg|mp3|wav|wave|vnd\.wave)$/
const PLAIN_VIDEO = /^video\/(mp4|quicktime|webm)$/
const FORMATS = { mp4: "m4a", opus: "ogg", "vnd.dlna.adts": "aac" }

function withoutConverter(type, size, rules, wanted) {
  const name = type.split("/")[1]
  const isSound = type.startsWith("audio/")
  const isPlain = isSound
    ? PLAIN_SOUND.test(type) || (rules.formats || []).includes(FORMATS[name] || name)
    : rules.video && PLAIN_VIDEO.test(type)
  if (wanted && isPlain && !(size > rules.played_bytes)) return ""
  if (!wanted) return isSound ? "sound" : "video"
  return rules.converter_mb ? "converter" : "content"
}

function notPlayed(file, rules) {
  if (rules.converts === undefined) return rules.opens ? "opens" : "content"
  const type = file.type.replace("/x-", "/")
  const isSound = type.startsWith("audio/")
  if (!rules.converts) {
    const wanted = isSound ? rules.sound : rules.video || rules.frames
    return withoutConverter(type, file.size, rules, wanted)
  }
  if (isSound) return rules.sound ? "" : "sound"
  if (rules.video) return ""
  return rules.frames ? "frames" : "video"
}

/** `heard` or `watched` when only the first part of a recording is played. */
async function whatIsCut(file, rules, fit) {
  const type = file.type.replace("/x-", "/")
  const how = type.startsWith("audio/") ? "heard" : "watched"
  if (fit[how] === Infinity || (await lengthOf(file)) <= fit[how] + SPARE_SECONDS) return ""
  // Without a converter only this one can be cut.
  if (!rules.converts && !/^audio\/(wav|wave|vnd\.wave)$/.test(type))
    return rules.converter_mb ? "converter" : "content"
  return how
}

const isPicture = async (file) =>
  PICTURE_TYPES.includes(file.type) ||
  (file.type.startsWith("image/") && Boolean(await asPicture(file)))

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

/**
 * `picture`, `sound`, `frames` (pictures from a video), `video`, `converter` (all once there is
 * one), `heard` and `watched` (the first part of a recording), `pages`, `few` (pages at once),
 * `rest`, `content`, `opens` (an agent with a program of its own is told its place), or "" when it
 * gets all of `file`. `fit` is what the message brings.
 */
export async function whatIsMissing(file, rules = {}, fit = fits(rules, 1, 0)) {
  const type = file.type || ""
  if (await isPicture(file)) {
    if (rules.pictures !== false) return ""
    return rules.opens ? "opens" : "picture"
  }
  if (RECORDING.test(type)) return notPlayed(file, rules) || whatIsCut(file, rules, fit)
  if (rules.opens) return "opens"
  if (rules.read_bytes && file.size > rules.read_bytes) return "content"
  if (type === "application/pdf") return fit.pages < PAGES ? "few" : "pages"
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

/** What a message with these `attachments` brings, and which of them have no place as pictures. */
async function crowd(attachments, rules, left) {
  const areShown = await Promise.all(
    attachments.map(({ file, kind }) =>
      file ? !left.includes(file) && isPicture(file) : kind === "image",
    ),
  )
  const pictures = attachments.filter((_, at) => areShown[at])
  const fit = fits(rules, attachments.length - pictures.length, pictures.length)
  return { fit, crowded: pictures.slice(fit.pictures).map((one) => one.file) }
}

/**
 * What to say of `attachments`: `[{ missing, names, time, count }]`, each kind once, `time` being
 * how much of a recording is played and `count` how many pages fit. Of the files a message has no
 * room for, those of a creature (`saves`) are `saved`, others `noRoom`; with `takesAny` nothing is
 * said of their size. A picture this model has
 * no room for is `crowded`.
 */
export async function givenNotes(attachments, rules, { saves = true, takesAny = false } = {}) {
  const files = attachments.map((one) => one.file).filter(Boolean)
  const found = new Map()
  const add = (missing, name) => found.set(missing, [...(found.get(missing) || []), name])
  const left = takesAny ? [] : leftOver(files)
  const { fit, crowded } = await crowd(attachments, rules, left)
  for (const file of files) {
    const missing =
      (await whatIsMissing(file, rules, fit)) || (crowded.includes(file) ? "crowded" : "")
    const noRoom = left.includes(file)
    // That it is saved says already that the creature opens it itself.
    if (missing && !(noRoom && ["content", "opens"].includes(missing))) add(missing, file.name)
    if (noRoom) add(saves ? "saved" : "noRoom", file.name)
  }
  return [...found].map(([missing, names]) => ({
    missing,
    names,
    ...(["heard", "watched"].includes(missing) && { time: playTime(fit[missing]) }),
    ...(missing === "few" && { count: fit.pages }),
  }))
}
