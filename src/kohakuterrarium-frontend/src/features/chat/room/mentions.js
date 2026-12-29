/** The members to pick from after an `@` in the composer. */

import { EVERYBODY_WORD } from "@/features/markdown/mentions"

import { isMine } from "./rows"

/**
 * The members whose name holds `word`: names that begin with it first, then those that wrote last.
 * Of several members, `all` for everyone comes after them, and then who can be called from
 * `outside` the team, as `{ name, outside: true }`.
 */
export function mentionable(members, rows, word, outside = []) {
  const last = new Map()
  rows.forEach((row, index) => !isMine(row) && last.set(row.sender, index))
  const place = (name) => last.get(name) ?? -1
  const begins = (name) => name.toLowerCase().startsWith(word)
  const found = members
    .filter((member) => member.name.toLowerCase().includes(word))
    .sort((a, b) => begins(b.name) - begins(a.name) || place(b.name) - place(a.name))
  const taken = members.some((member) => member.name === EVERYBODY_WORD)
  const called = outside
    .filter(({ name }) => name.toLowerCase().includes(word))
    .map(({ name }) => ({ name, outside: true }))
  if (members.length < 2 || taken || !EVERYBODY_WORD.startsWith(word)) return [...found, ...called]
  return [...found, { name: EVERYBODY_WORD, everybody: true }, ...called]
}
