/** The diary as the page shows it: days, and in each the wakes with something in them. */

import { dayName } from "@/features/gems/model/times"

const isQuiet = (entry) => entry.nothing && !entry.error

/** The words for why a Gem woke up. */
export const whyText = (why, t) =>
  why.kind === "other"
    ? why.text
    : t(`gems.why.${why.kind}${why.text ? "Text" : ""}`, { text: why.text })

/**
 * `entries` (newest first) by day: `[{key, label, rows}]`. A row is `{key, entry}`,
 * or `{key, quiet: [entries]}` for wakes in a row that found nothing.
 */
export function diaryDays(entries, t, locale, now = new Date()) {
  const days = []
  for (const entry of entries) {
    const key = new Date(entry.started * 1000).toDateString()
    if (days.at(-1)?.key !== key)
      days.push({ key, label: dayName(entry.started, t, locale, now), rows: [] })
    const rows = days.at(-1).rows
    if (!isQuiet(entry)) rows.push({ key: entry.seq, entry })
    else if (rows.at(-1)?.quiet) rows.at(-1).quiet.push(entry)
    else rows.push({ key: entry.seq, quiet: [entry] })
  }
  return days
}

/** What a wake told the user, the sessions it worked in, and everything else it did. */
export function deeds(entry) {
  const did = entry.did || []
  const sessions = new Map()
  for (const one of did) {
    if (!["started", "continued"].includes(one.do)) continue
    if (!sessions.has(one.session)) sessions.set(one.session, one)
  }
  return {
    told: did.filter((one) => one.do === "told"),
    sessions: [...sessions.values()],
    others: did.filter((one) => !["told", "started", "continued"].includes(one.do)),
  }
}
