/** The message that an answer in the chat with one creature quotes: from a row, and back to it. */

import { answerRows } from "@/features/chat/message/answers"
import { lettersOf, spokenOf, turnsOf } from "@/features/chat/room/rows"
import { quoteOf } from "@/state/message/answered"

const isMine = (row) => row.role === "user"
const isText = (part) => part.type === "text" && part.content && lettersOf(part.content)

/** The last thing an answer of the creature says. */
function lastWords(rows) {
  const texts = rows.flatMap(
    (row) => row.parts?.filter(isText).map((part) => part.content) ?? row.content,
  )
  return texts.filter(Boolean).at(-1) || ""
}

/** The names of the pictures and files in `parts`. */
const filesIn = (parts) =>
  (parts || [])
    .filter((part) => part.type === "image_url" || part.type === "file")
    .map((part) => part.meta?.source_name || part.file?.name || "image")

/**
 * What an answer to the message at `index` of `rows` tells of it. `words` are those of a user's
 * message that is shown other than it was sent, `chosen` what the user selected in it.
 */
export function quoteOfRow(rows, index, { words = "", chosen = "" } = {}) {
  const row = rows[index]
  const mine = isMine(row)
  const whole = mine ? [row] : answerRows(rows, index)
  const parts = mine ? row.contentParts : whole.flatMap((one) => one.parts || [])
  const before = rows.slice(0, rows.indexOf(whole[0] || row)).findLast(isMine)
  return quoteOf({
    by: mine ? "user" : "creature",
    turn: row.turnIndex,
    text: spokenOf(words || (mine ? row.content : lastWords(whole)) || ""),
    chosen,
    name: mine ? row.writtenBy : "",
    files: filesIn(parts),
    tools: (parts || []).filter((part) => part.type === "tool").map((part) => part.name),
    before: spokenOf(before?.content || ""),
  })
}

/** What a row says, letter by letter, as `quoteOf` puts it. */
const saidBy = (row) =>
  row.parts
    ? row.parts.filter(isText).map((part) => lettersOf(part.content))
    : [lettersOf(row.content || "")]

/** Whether `row` says the quoted `text`, which can be cut at its end. */
function holds(row, text) {
  const probe = lettersOf(String(text).replace(/…$/, ""))
  return Boolean(probe) && saidBy(row).some((said) => said.includes(probe))
}

/** Whether the quote tells of another version of what `row` of `rows` shows. */
export function isOtherVersion(rows, row, { turn, text }) {
  if (!text || holds(row, text)) return false
  const versions = (one) => Math.max(one.assistantBranchCount || 1, one.userGroupCount || 1)
  return rows.some((one) => one.turnIndex === turn && versions(one) > 1)
}

/**
 * The row of `rows` that a quote tells of: in its turn the one with its words, else the nearest
 * by the same writer, else where the turn begins; null without one. With `more` above them, a
 * turn whose beginning is not there is not settled yet.
 */
export function answeredRow(rows, { by, turn, text }, more = false) {
  const numbered = turn != null && rows.some((row) => row.turnIndex != null)
  const turns = numbered ? turnsOf(rows) : []
  const among = rows.filter(
    (row, at) =>
      (!numbered || turns[at] === turn) && row.role === (by === "user" ? "user" : "assistant"),
  )
  const found = text && among.findLast((row) => holds(row, text))
  if (found || !numbered) return found || null
  if (more && !rows.some((row) => row.turnIndex != null && row.turnIndex < turn)) return null
  const nearest = by === "user" ? among[0] : among.at(-1)
  return nearest || rows[turns.indexOf(turn)] || null
}

const keyOf = (node) =>
  (node?.nodeType === Node.ELEMENT_NODE ? node : node?.parentElement)?.closest("[data-message-key]")
    ?.dataset.messageKey

/** The text the user selected, when it is in the drawn `rows`; else "". */
export function chosenIn(rows) {
  const selection = window.getSelection?.()
  if (!selection?.rangeCount || selection.isCollapsed) return ""
  const { startContainer, endContainer, endOffset } = selection.getRangeAt(0)
  const keys = rows.map((row) => String(row.id))
  const isInside = (node) => keys.includes(keyOf(node))
  // Three clicks select up to the beginning of what follows.
  const ends = isInside(endContainer) || endOffset === 0
  return isInside(startContainer) && ends ? String(selection).trim() : ""
}
