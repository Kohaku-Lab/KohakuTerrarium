/**
 * The conversation with a Gems and its diary as one stream, oldest first. A wake is a turn of
 * the conversation: its row carries when the wake began (`wake`), which is `started` of its
 * entry in the diary; rows of an older KT are joined by their time. Pure functions.
 */

import { dayName } from "@/state/gems/times"

/** Seconds by which the row of a wake may lie outside of its entry. */
const NEAR_S = 5

export const isQuiet = (entry) => entry.nothing && !entry.error
/** What it did while it talked; the conversation itself shows that. */
export const isTalk = (entry) => entry.why.length === 1 && entry.why[0].kind === "talk"
export const dayOf = (seconds) => new Date(seconds * 1000).toDateString()

/** What a row begins: "talk", "wake", "aside" for the words of another creature, or "" for nothing. */
function begins(row) {
  if (row.role === "user") return "talk"
  if (row.midTurn) return ""
  if (row.inbound) return "aside"
  if (row.role !== "trigger") return ""
  return row.why ? "wake" : "talk"
}

/** `rows` as turns `{kind, at, wake, rows}`; the first is "cut" when its beginning is not loaded. */
export function turnsOf(rows) {
  const turns = []
  let at = 0
  for (const row of rows) {
    at = row.at || at
    const kind = begins(row)
    if (kind || !turns.length) turns.push({ kind: kind || "cut", at, wake: row.wake, rows: [row] })
    else turns.at(-1).rows.push(row)
  }
  return turns
}

/** Gives every wake among `turns` its entry of the diary; the entries that are left over. */
function join(turns, entries) {
  const left = new Set(entries)
  const byStart = new Map(entries.map((entry) => [entry.started, entry]))
  let from = 0
  for (const turn of turns) {
    if (!["wake", "cut"].includes(turn.kind)) continue
    while (from < entries.length && entries[from].ended + NEAR_S < turn.at) from += 1
    const near = entries[from]
    const found =
      turn.wake != null
        ? byStart.get(turn.wake)
        : near && near.started - NEAR_S <= turn.at && left.has(near)
          ? near
          : null
    if (!found) continue
    Object.assign(turn, { kind: "wake", entry: found })
    left.delete(found)
  }
  return [...left]
}

/**
 * The stream: `[{kind, at, …}]`, oldest first.
 *
 * - "talk" `{turn}`: words of the user and the answer, or the beginning that is not loaded
 * - "wake" `{turn, entry}`: `entry` is null while it runs, `turn` for one the conversation lacks
 * - "quiet" `{turns, quiet, days}`: all wakes of a day that found nothing (`quiet`, newest
 *   first), where the last of them was; with `days`, of several days without anything else
 * - "aside" `{turns}`: what other creatures wrote to it; those to which it said nothing to the
 *   user are one, while no other thing lies between them
 *
 * `rows` are `{key, role, at, why, wake, midTurn, inbound, says, asks, made}`, `entries` those
 * of the diary, oldest first; `whole` tells whether the conversation is loaded from its beginning.
 */
export function streamOf(rows, entries, { whole = true } = {}) {
  const turns = turnsOf(rows)
  const wakes = entries.filter((entry) => !isTalk(entry))
  const alone = join(turns, wakes)
  const since = whole || !turns.length ? -Infinity : turns[0].at
  const items = [
    ...turns.map((turn) => ({ kind: turn.kind === "cut" ? "talk" : turn.kind, at: turn.at, turn })),
    ...alone
      .filter((entry) => entry.started >= since)
      .map((entry) => ({ kind: "wake", at: entry.started, turn: null, entry })),
  ].map((item) => withQuiet({ entry: item.turn?.entry ?? null, ...item }))
  items.sort((a, b) => a.at - b.at)
  return joinDays(joinAsides(quietByDay(items)))
}

function withQuiet({ entry, ...item }) {
  if (item.kind !== "wake") return item
  if (!entry || !isQuiet(entry)) return { ...item, entry }
  return { kind: "quiet", at: item.at, turns: item.turn ? [item.turn] : [], quiet: [entry] }
}

/** The quiet wakes of a day take one line, where the last of them was. */
function quietByDay(items) {
  const days = new Map()
  const kept = []
  for (const item of [...items].reverse()) {
    const last = item.kind === "quiet" ? days.get(dayOf(item.at)) : null
    if (last) {
      last.quiet.push(...item.quiet)
      last.turns.push(...item.turns)
      continue
    }
    if (item.kind === "quiet") days.set(dayOf(item.at), item)
    kept.push(item)
  }
  return kept.reverse()
}

/** Whether a row is for the user: words of its own, a question or a thing it made. */
export const isForUser = (row) => !row.inbound && !!(row.says || row.asks || row.made)

function joinAsides(items) {
  const joined = []
  for (const item of items) {
    const before = joined.at(-1)
    if (item.kind !== "aside") {
      joined.push(item)
      continue
    }
    const tells = item.turn.rows.some(isForUser)
    if (!tells && before?.kind === "aside" && !before.tells && dayOf(before.at) === dayOf(item.at))
      before.turns.push(item.turn)
    else joined.push({ kind: "aside", at: item.at, turns: [item.turn], tells })
  }
  return joined
}

/** Whether nothing else is of the day of the item at `index`. */
function isAlone(items, index) {
  const day = dayOf(items[index].at)
  return [items[index - 1], items[index + 1]].every((other) => !other || dayOf(other.at) !== day)
}

/** Days in a row with nothing but quiet wakes are one line. */
function joinDays(items) {
  const joined = []
  for (const [at, item] of items.entries()) {
    const before = joined.at(-1)
    const alone = isAlone(items, at) && before && isAlone(items, at - 1)
    if (item.kind === "quiet" && before?.kind === "quiet" && alone) {
      joined[joined.length - 1] = {
        ...item,
        from: before.from ?? before.at,
        turns: [...item.turns, ...before.turns],
        quiet: [...item.quiet, ...before.quiet],
        days: true,
      }
    } else joined.push(item)
  }
  return joined
}

/** The heading above an item when its day is another one than that of the item before; else "". */
export function dayHeading(item, before, t, locale, now = new Date()) {
  if (before && dayOf(before.at) === dayOf(item.at)) return ""
  const day = dayName(item.at, t, locale, now)
  if (!item.from) return day
  return t("gems.day.range", { from: dayName(item.from, t, locale, now), to: day })
}
