/** The way from a tool call to the screen its creature works at; a host without such a view provides none. */

import { inject, provide } from "vue"

import { argsOf } from "@/features/chat/tools/toolArgs"
import { toolOf } from "@/features/chat/tools/toolDraft"

const SCREEN_LINK_KEY = Symbol("kt-screen-link")
const COMPUTER_TOOLS = new Set(["computer_look", "computer_do"])
export const BROWSER = "browser"

/**
 * `link` is `{ open(place, kept, creature), pathOf(place, creature), named(place, creature), fileOf(path) }`:
 * the first shows the screen beside the chat, or the address `kept` of its last picture when it
 * does not run ("" when there is none, null for a screen that is to run); the second is the
 * address of its live pictures, empty when none can be had; the third is the place that an empty
 * one means; the last is the address of a kept picture.
 */
export function provideScreenLink(link) {
  provide(SCREEN_LINK_KEY, link)
}

export function useScreenLink() {
  return inject(SCREEN_LINK_KEY, null)
}

export const inBrowser = (call) => toolOf(call.name).startsWith(`${BROWSER}_`)

export const worksAtScreen = (call) =>
  call.kind !== "subagent" && (COMPUTER_TOOLS.has(toolOf(call.name)) || inBrowser(call))

/** The place a call names, empty for the first one the creature has. */
export function placeOf(call) {
  if (inBrowser(call)) return BROWSER
  const place = argsOf(call)?.place
  return typeof place === "string" ? place : ""
}

/** Whether `row` opens a turn: what the user, a trigger or another creature said to it. */
const opensTurn = (row) => row.role === "user" && !row.injectedMidTurn && !row.queued
const sameTurn = (one, other) =>
  one.turnIndex == null || other.turnIndex == null || one.turnIndex === other.turnIndex

/** The rows of the turn that `rows[at]` belongs to, up to it. */
function turnUpTo(rows, at) {
  let from = at
  while (from > 0 && !opensTurn(rows[from - 1]) && sameTurn(rows[from - 1], rows[at])) from--
  return rows.slice(from, at + 1)
}

const isLastTurn = (rows, at) =>
  rows.slice(at + 1).every((row) => !opensTurn(row) && sameTurn(row, rows[at]))

/**
 * The cards that stand in `row`: `{ id, place, kept }` for the call before which each stands.
 *
 * A turn has one for each screen it works at, at its first call there. While the turn is
 * `running` that is a live one, afterwards what was `kept` of the screen.
 */
export function screenCards(rows, row, { running = false, named = (place) => place } = {}) {
  const calls = (row.parts || []).filter((part) => part.type === "tool" && worksAtScreen(part))
  if (!calls.length) return []
  const at = rows.lastIndexOf(row)
  const live = running && at >= 0 && isLastTurn(rows, at)
  const before = live ? turnUpTo(rows, at).slice(0, -1) : []
  const seen = new Set(
    before.flatMap((one) =>
      (one.parts || [])
        .filter((p) => p.type === "tool" && worksAtScreen(p))
        .map((p) => named(placeOf(p))),
    ),
  )
  const cards = []
  for (const call of calls) {
    const place = call.screen?.place || named(placeOf(call))
    if (call.screen) cards.push({ id: call.id, place, kept: call.screen })
    else if (live && !seen.has(place)) cards.push({ id: call.id, place, kept: null })
    seen.add(place)
  }
  return cards
}
