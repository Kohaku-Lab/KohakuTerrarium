/** Picking a member's name after an `@` in the composer. */

import { isMine } from "./rows"

/** The `@name` begun before `caret` in `text` as `{ start, word }`, or null. */
export function begunMention(text, caret) {
  const match = /(^|[^A-Za-z0-9._])@([^\s@]*)$/.exec(text.slice(0, caret))
  if (!match) return null
  return { start: caret - match[2].length - 1, word: match[2].toLowerCase() }
}

/** The members whose name holds `word`: names that begin with it first, then those that wrote last. */
export function mentionable(members, rows, word) {
  const last = new Map()
  rows.forEach((row, index) => !isMine(row) && last.set(row.sender, index))
  const place = (name) => last.get(name) ?? -1
  const begins = (name) => name.toLowerCase().startsWith(word)
  return members
    .filter((member) => member.name.toLowerCase().includes(word))
    .sort((a, b) => begins(b.name) - begins(a.name) || place(b.name) - place(a.name))
}

/** `text` with `@name ` from `start` to `end`, and where the caret goes. */
export function withMention(text, start, end, name) {
  const before = text.slice(0, start)
  const head = `${before}${/[A-Za-z0-9._]$/.test(before) ? " " : ""}@${name} `
  return { text: head + text.slice(end).replace(/^ /, ""), caret: head.length }
}
