/** The diary as the page shows it: days, and in each the wakes with something in them. */

import { dayName } from "@/features/gems/model/times"
import { clockTime } from "@/platform/time/clockTime"

const isQuiet = (entry) => entry.nothing && !entry.error

/** The words for what kept a wake from its end; `whole` adds what the error itself says. */
export function troubleText(trouble, t, { whole = false } = {}) {
  if (!trouble) return ""
  const said = (trouble.text || "").replace(/[.\s]+$/, "")
  if (trouble.kind === "other") return said
  const words = t(`gems.trouble.${trouble.kind}`)
  return whole && said ? `${words} · ${said}` : words
}

/** The rows of one day, its wakes that found nothing together at the end. */
function quietLast(rows) {
  const quiet = rows.flatMap((row) => row.quiet || [])
  if (quiet.length < 2) return rows
  return [...rows.filter((row) => !row.quiet), { key: quiet[0].seq, quiet }]
}

const onlyQuiet = (day) => day.rows.length === 1 && !!day.rows[0].quiet

/**
 * `entries` (newest first) by day: `[{key, label, rows}]`. A row is `{key, entry}`,
 * or `{key, quiet: [entries]}` for wakes in a row that found nothing; of a day that is
 * over they are one row, after the others. Days in a row with nothing else in them are
 * one, from the first to the last.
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
  const today = now.toDateString()
  for (const day of days) if (day.key !== today) day.rows = quietLast(day.rows)
  const shown = []
  for (const day of days) {
    const newer = shown.at(-1)
    if (!newer || !onlyQuiet(newer) || !onlyQuiet(day)) {
      shown.push({ ...day, to: day.label })
      continue
    }
    newer.label = t("gems.day.range", { from: day.label, to: newer.to })
    newer.rows[0].quiet.push(...day.rows[0].quiet)
    newer.rows[0].days = true
  }
  return shown.map(({ key, label, rows }) => ({ key, label, rows }))
}

/** One line for wakes that found nothing: how often, and within one day from when to when. */
export function quietText({ quiet, days }, t) {
  if (quiet.length === 1) return t("gems.diary.quiet")
  const text = t("gems.diary.quietMany", { n: quiet.length })
  if (days) return text
  return t("gems.diary.within", {
    from: clockTime(quiet.at(-1).started),
    to: clockTime(quiet[0].started),
    text,
  })
}

/** What a wake told the user, what it asked them, its sessions, the settings it changed, and everything else it did. */
export function deeds(entry) {
  const did = entry.did || []
  const sessions = new Map()
  for (const one of did) {
    if (!["started", "continued"].includes(one.do)) continue
    if (!sessions.has(one.session)) sessions.set(one.session, one)
  }
  return {
    told: did.filter((one) => one.do === "told"),
    asked: did.filter((one) => one.do === "asked"),
    sessions: [...sessions.values()],
    set: did.filter((one) => one.do === "set"),
    others: did.filter((one) => !["told", "asked", "started", "continued", "set"].includes(one.do)),
  }
}

/** The last part of a path. */
export const nameOf = (path) => path.split(/[\\/]/).filter(Boolean).at(-1) || path
