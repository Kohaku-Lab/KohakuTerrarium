/** What the page reads from the rows of a channel (see `features/chat/store/inbound/channelRow.js`). */

import { rowText } from "@/features/chat/message/answers"
import { splitMentions } from "@/features/markdown/mentions"
import { bareModelName } from "@/features/models/inventory/modelName"
import { extractTextPreview } from "@/state/message/multimodal"
import { plainLine } from "@/state/message/plainText"
import { splitMarkup } from "@/features/chat/widgets/ktui/markup"
import { dateLanguage, dateText } from "@/platform/time/dateText"

const PAUSE_MS = 25 * 60 * 1000
const QUOTE_CHARS = 160
const INLINE_UI = "[inline UI]"
// A fence is matched first, so the `<ui>` of an example stays.
const UI_IN_LINE = /((`{3,}|~{3,})[\s\S]*?(?:\2|$))|<ui(?=[\s>/])[\s\S]*?(?:<\/ui>|$)/g

/** The channel a conversation key names, or "" for a creature's conversation. */
export const channelOf = (tabKey) => (tabKey?.startsWith("ch:") ? tabKey.slice(3) : "")

/** The id that answers name; rows of old sessions have only the one of the page. */
export const messageId = (row) => row?.message_id || row?.id || ""

/** Whether the user wrote it: only creatures have a sender id. */
export const isMine = (row) => row?.sender === "human" && !row.senderId

/**
 * The tab of a sender from outside every session, `outside:gem:<id>` or
 * `outside:symbiont:<id>`; null for a creature.
 */
export function pageOfOutside(senderId, name) {
  const [, kind, id] = /^outside:(gem|symbiont):(.+)$/.exec(senderId || "") || []
  return kind ? { kind, id: `${kind}:${id}`, name } : null
}

/** Whether a creature speaks to the user in `row`: with `@human`, or by answering a message of theirs. */
export const speaksToYou = (row, names = []) =>
  !isMine(row) &&
  ((row?.quote?.sender === "human" && !row.quote.sender_id) ||
    splitMentions(textOf(row), names).some((piece) => piece.me))

/** The machine the creature `name` of `session` is on, "" for one that is not in it now. */
export function machineOfSender(session, name) {
  const creature = (session?.creatures || []).find((one) => one.name === name)
  return creature ? creature.home_node || session.home_node || "_host" : ""
}

const timeOf = (row) => Date.parse(row?.timestamp || "") || 0
const dayOf = (ms) => new Date(ms).toDateString()

/**
 * Who joined and who left the channel after which row, by row id, as
 * `[{ joined, names }]`. `lines` are the channel's `{ creature_id, name, ts,
 * joined }`, oldest first. What came before the first row and what was undone
 * before the next one is left out.
 */
export function comingsAfter(rows, lines) {
  const byRow = new Map()
  let at = rows.length - 1
  for (const line of [...lines].reverse()) {
    while (at >= 0 && !(timeOf(rows[at]) && timeOf(rows[at]) <= line.ts * 1000)) at -= 1
    if (at < 0) break
    const id = messageId(rows[at])
    if (!byRow.has(id)) byRow.set(id, new Map())
    const changes = byRow.get(id)
    const last = changes.get(line.creature_id)?.last || line
    changes.set(line.creature_id, { first: line, last })
  }
  const comings = new Map()
  for (const [id, changes] of byRow) {
    const lasting = [...changes.values()]
      .filter(({ first, last }) => first.joined === last.joined)
      .map(({ last }) => last)
    const named = [false, true]
      .map((joined) => ({
        joined,
        names: lasting.filter((line) => line.joined === joined).map((line) => line.name),
      }))
      .filter(({ names }) => names.length)
    named.forEach(({ names }) => names.reverse())
    if (named.length) comings.set(id, named)
  }
  return comings
}

/**
 * Who reads which message of `channel` later, by message id. `waits` is
 * `[{ member, waiting }]` with the events that wait for each member. Of messages that
 * follow each other and wait for the same members only the last one says it.
 */
export function laterReaders(rows, waits, channel) {
  const readers = new Map()
  for (const { member, waiting } of waits)
    for (const item of waiting)
      if (item.later && item.channel === channel && item.message_id)
        readers.set(item.message_id, [...(readers.get(item.message_id) || []), member])
  const namesAt = (row) => (readers.get(messageId(row)) || []).map((one) => one.name).join("\n")
  rows.forEach((row, at) => {
    if (namesAt(row) && namesAt(row) === namesAt(rows[at + 1])) readers.delete(messageId(row))
  })
  return readers
}

/** Whether the time stands over `row`: after a long pause and on a new day. */
export function opensTime(row, before) {
  const now = timeOf(row)
  if (!now) return false
  const last = before?.role === "channel" ? timeOf(before) : 0
  return !last || now - last > PAUSE_MS || dayOf(now) !== dayOf(last)
}

/** Whether `row` names its sender: another one or another model wrote before it, or the time stands between. */
export function opensRun(row, before) {
  if (before?.role !== "channel") return true
  if (before.sender !== row.sender || (before.senderId || "") !== (row.senderId || "")) return true
  if (bareModelName(before.model) !== bareModelName(row.model)) return true
  return opensTime(row, before)
}

const TIME = { hour: "2-digit", minute: "2-digit" }

/** The time of day of a row, or "". */
export function clockOf(row, locale) {
  const ms = timeOf(row)
  return ms ? dateText(new Date(ms), TIME, locale) : ""
}

/** "Today" or "Yesterday" for the moment `ms`, else "". */
function nearDay(ms, locale, now) {
  const midnight = (at) => new Date(at).setHours(0, 0, 0, 0)
  const days = Math.round((midnight(ms) - midnight(now)) / 86400000)
  if (days !== 0 && days !== -1) return ""
  const word = new Intl.RelativeTimeFormat(dateLanguage(locale), { numeric: "auto" })
  const day = word.format(days, "day")
  return `${day[0].toLocaleUpperCase(dateLanguage(locale))}${day.slice(1)}`
}

/** What a date shows: the year only when it is another one. */
function dateParts(ms, now) {
  const sameYear = new Date(ms).getFullYear() === now.getFullYear()
  return { month: "short", day: "numeric", ...(sameYear ? {} : { year: "numeric" }) }
}

/** The day and time of a row: "Today 14:02", "Yesterday 09:10", "Dec 3, 09:10". */
export function momentOf(row, locale, now = new Date()) {
  const ms = timeOf(row)
  if (!ms) return ""
  const near = nearDay(ms, locale, now)
  if (near) return `${near} ${clockOf(row, locale)}`
  return dateText(new Date(ms), { ...dateParts(ms, now), ...TIME }, locale)
}

/** The day of `row` when it is another one than that of the row `before` it, else "". */
export function dayWords(row, before, locale, now = new Date()) {
  const ms = timeOf(row)
  const last = before?.role === "channel" ? timeOf(before) : 0
  if (!ms || (last && dayOf(last) === dayOf(ms))) return ""
  const near = nearDay(ms, locale, now)
  return near || dateText(new Date(ms), { weekday: "short", ...dateParts(ms, now) }, locale)
}

/** The text of a message as it was written; pictures and files as short words. */
export function textOf(row) {
  const parts = row?.contentParts?.length ? row.contentParts : row?.content
  return extractTextPreview(parts, Infinity)
}

const withoutUi = (text, word) =>
  splitMarkup(text)
    .map((part) =>
      part.kind === "ui" ? word : part.text.replace(UI_IN_LINE, (_, fence) => fence || word),
    )
    .join("")

/** The text of a message to read outside its row, inline UI as a short word. */
export const readableOf = (row) => withoutUi(textOf(row), INLINE_UI)

/** What `text` says without its inline UI; one that is only that is named. */
export const spokenOf = (text) => withoutUi(text, "").trim() || (text.trim() && INLINE_UI)

/** The letters of a `text` in Markdown, by which one is found in another. */
export const lettersOf = (text) => plainLine(spokenOf(text)).replace(/\s+/g, "")

/** The text of a message to copy, without inline UI; one that is only that stays as written. */
export function copyableOf(row) {
  const text = textOf(row)
  return withoutUi(text, "").trim() || text
}

// `[inline UI]`, `[image map.png]` and `[file: notes.md]`, as the server and the page write them.
const PART = /\[(inline UI|image|file|attachment)(?::? ([^\]]*))?\]/g
const PART_TEXT = { "inline UI": "ui", image: "image", file: "file", attachment: "image" }

/** `text` with the words for inline UI, pictures and files in the user's language (`t`). */
export const inLanguage = (text, t) =>
  text.replace(
    PART,
    (_, kind, name) => `[${t(`room.part.${PART_TEXT[kind]}`)}${name ? ` ${name}` : ""}]`,
  )

/** What `text`, written in Markdown and with inline UI, says on one line. */
export const lineOf = (text, t) => inLanguage(plainLine(withoutUi(text || "", INLINE_UI)), t)

/** The quote of a row on one line. */
export function quoteOf(row) {
  const text = Array.from(plainLine(readableOf(row))).slice(0, QUOTE_CHARS)
  return { sender: row.sender, sender_id: row.senderId || "", text: text.join("") }
}

const hasText = (row) =>
  row.role === "assistant" &&
  Boolean(row.content || row.parts?.some((part) => part.type === "text"))

/** Where a creature's own chat answers the channel message `id`, or null. */
export function answerTo(rows, id) {
  const asked = rows.findIndex((row) => row.role === "trigger" && row.messageId === id)
  return (asked >= 0 && rows.slice(asked).find(hasText)) || null
}

/**
 * Of those who answered `row` in their own chat, who was meant by it and said nothing in the
 * channel: the names it calls, whom it answers, or everyone when the user wrote it to nobody.
 */
export function answeredApart(row, rows, names) {
  const answered = row.answeredBy || []
  if (!answered.length) return []
  const pieces = splitMentions(textOf(row), names)
  const called = pieces.filter((piece) => piece.name && !piece.me && !piece.everybody)
  const meant = new Set(called.map((piece) => piece.name))
  if (row.quote?.sender_id) meant.add(row.quote.sender)
  const toAll = pieces.some((piece) => piece.everybody) || (!meant.size && isMine(row))
  const id = messageId(row)
  const here = new Set(rows.filter((one) => one.replyTo === id).map((one) => one.sender))
  return answered.filter((name) => (toAll || meant.has(name)) && !here.has(name))
}

// A found text can be cut anywhere, so each mark goes by itself, with its partner or without.
const squeezed = (text) =>
  (/\|\s*:?--/.test(text) ? text.replace(/\|(?:\s*:?-+:?\s*(?:\||$))+|\|/gm, "") : text)
    .replace(/!?\[([^\]]*)\]\([^)\s]*\)/g, "$1")
    .replace(/(^|\s)(?:[-*] \[[ xX]\]|#{1,6})(?=\s)/g, "$1")
    .replace(/^\s*>\s/gm, "")
    .replace(/```\w*|[*`]|\s+/g, "")
const PROBE_CHARS = 40

/**
 * The first characters of a found `text` by which its place is known again, without spaces. The
 * search writes the name of the `tool` before the words of a call or a result.
 */
export function probeOf(text, tool = "") {
  const words = String(text || "")
  const from = tool && words.startsWith(`${tool}: `) ? tool.length + 2 : 0
  return squeezed(words.slice(from)).slice(0, PROBE_CHARS)
}

const shownOf = (value) => (typeof value === "string" ? value : JSON.stringify(value ?? ""))

/** How much of a call the found `text` tells, 0 to 1: its result, or the values it was called with. */
function shareOf({ args, result }, { tool, text }) {
  const probe = probeOf(text, tool)
  if (probe && squeezed(shownOf(result)).includes(probe)) return 1
  const said = squeezed(text)
  const values = Object.values(args || {}).map((value) => probeOf(shownOf(value)))
  return values.filter((value) => said.includes(value)).length / (values.length || 1)
}

/** The call of `tool` in `row` that `text` tells most of, `{ call, share }`; without a call share -1. */
export function callOf(row, { tool, text }) {
  let best = { call: null, share: -1 }
  for (const call of row.parts || []) {
    if (call.type !== "tool" || call.name !== tool) continue
    const share = shareOf(call, { tool, text })
    if (share > best.share) best = { call, share }
  }
  return best
}

/** The turn of each row; one without a number belongs to the turn that goes on below it. */
export function turnsOf(rows) {
  const turns = rows.map((row) => row.turnIndex)
  for (let at = turns.length - 2; at >= 0; at--) turns[at] ??= turns[at + 1]
  return turns
}

/** What a row says; a trigger shows its name and has what it brought folded in. */
const textsOf = (row) => [rowText(row) || textOf(row), row.triggerContent || ""]

/**
 * Where turn `turn` says `text` or calls `tool`, else where that turn begins, or null. `rows` are
 * a creature's own chat; with `more` above them, a turn whose beginning is not there is not
 * settled yet. Rows of a history without turn numbers are found by their text alone.
 */
export function saidAt(rows, { turn, text, tool = "" }, more = false) {
  const numbered = turn != null && rows.some((row) => row.turnIndex != null)
  const among = numbered ? rows.filter((row) => row.turnIndex === turn) : rows
  const probe = probeOf(text, tool)
  const share = (row) => callOf(row, { tool, text }).share
  const says = (row) =>
    tool ? share(row) === 1 : textsOf(row).some((said) => squeezed(said).includes(probe))
  const turns = numbered ? turnsOf(rows) : []
  const found = probe && rows.find((row, at) => (!numbered || turns[at] === turn) && says(row))
  if (found || !numbered) return found || null
  if (more && !rows.some((row) => row.turnIndex != null && row.turnIndex < turn)) return null
  const calling = tool ? among.filter((row) => share(row) >= 0) : []
  return calling.sort((a, b) => share(b) - share(a))[0] || among[0] || null
}

/** Tells of a record of the saved history whether it is before what `saidAt` looks for, or is it. */
export function reaches({ turn, text, tool = "" }) {
  const probe = probeOf(text, tool)
  return (record) => {
    if (turn != null && record.turn_index > 0) return record.turn_index < turn
    if (!probe) return false
    if (!tool) return squeezed(shownOf(record.content)).includes(probe)
    const { name, args, output: result } = record
    return callOf({ parts: [{ type: "tool", name, args, result }] }, { tool, text }).share === 1
  }
}

/** The row of `rows` with message id `id`, or null. */
export const findRow = (rows, id) => (id && rows.find((row) => messageId(row) === id)) || null
