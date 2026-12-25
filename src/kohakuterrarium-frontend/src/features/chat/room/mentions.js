/** The members to pick from after an `@` in the composer. */

import { isMine } from "./rows"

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
