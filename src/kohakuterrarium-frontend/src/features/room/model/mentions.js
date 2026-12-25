/** The members to pick from after an `@` in the composer. */

import { EVERYBODY_WORD } from "@/features/chat/markdown/mentions"

import { isMine } from "./rows"

/**
 * The members whose name holds `word`: names that begin with it first, then those that wrote last.
 * Of several members, `all` for everyone is the last to pick.
 */
export function mentionable(members, rows, word) {
  const last = new Map()
  rows.forEach((row, index) => !isMine(row) && last.set(row.sender, index))
  const place = (name) => last.get(name) ?? -1
  const begins = (name) => name.toLowerCase().startsWith(word)
  const found = members
    .filter((member) => member.name.toLowerCase().includes(word))
    .sort((a, b) => begins(b.name) - begins(a.name) || place(b.name) - place(a.name))
  const taken = members.some((member) => member.name === EVERYBODY_WORD)
  if (members.length < 2 || taken || !EVERYBODY_WORD.startsWith(word)) return found
  return [...found, { name: EVERYBODY_WORD, everybody: true }]
}
