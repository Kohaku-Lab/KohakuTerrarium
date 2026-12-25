/** The days a schedule names, as a config writes them: `mon` to `sun`, 1 to 31 and `last`. */

import { dateLanguage, dateText } from "@/platform/time/dateText"

export const WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
export const LAST = "last"
/** The days of a month as one picks them; its 31st and its last day are the same. */
export const MONTH_DAYS = [...Array.from({ length: 30 }, (_, i) => i + 1), LAST]

const ORDER = [...WEEKDAYS, ...MONTH_DAYS]

function dayOf(written) {
  const word = String(written).trim().toLowerCase()
  const day = Number(word) === 31 ? LAST : Number(word) || word
  return ORDER.includes(day) ? day : WEEKDAYS.find((one) => word.startsWith(one))
}

/** The known days in `written`, a list or a text, each once and in order. */
export function readDays(written) {
  const all = typeof written === "string" ? written.split(/[\s,]+/) : [written ?? []].flat()
  const found = new Set(all.map(dayOf))
  return ORDER.filter((day) => found.has(day))
}

/** The name of a weekday in the language of the page, or in `shown`. */
export function weekdayName(day, weekday = "long", shown) {
  // 2024-01-01 was a Monday.
  return dateText(new Date(2024, 0, 1 + WEEKDAYS.indexOf(day)), { weekday }, shown)
}

const together = (words, shown) =>
  new Intl.ListFormat(dateLanguage(shown), { type: "conjunction" }).format(words)

/** The weekdays of `known` by name; three or more in a row are one, "Monday to Friday". */
function weekWords(known, t, shown) {
  const name = (day) => weekdayName(day, "long", shown)
  const runs = []
  for (const day of known.filter((one) => WEEKDAYS.includes(one))) {
    const last = runs.at(-1)
    if (last && WEEKDAYS.indexOf(last.at(-1)) === WEEKDAYS.indexOf(day) - 1) last.push(day)
    else runs.push([day])
  }
  return runs.flatMap((run) =>
    run.length < 3 ? run.map(name) : t("days.span", { from: name(run[0]), to: name(run.at(-1)) }),
  )
}

/** `days` in words, such as "Every Monday and Thursday"; "" when it names none. */
export function daysText(days, t, shown) {
  const known = readDays(days)
  const week = weekWords(known, t, shown)
  const month = known
    .filter((day) => !WEEKDAYS.includes(day))
    .map((day) => (day === LAST ? t("days.last") : t("days.nth", { n: day })))
  return [
    week.length && t("days.week", { days: together(week, shown) }),
    month.length && t("days.month", { days: together(month, shown) }),
  ]
    .filter(Boolean)
    .join(" · ")
}
