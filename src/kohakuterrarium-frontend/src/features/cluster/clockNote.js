/** The clock of another machine, as the Machines page tells it. */

// The page shows times to the minute.
const TOLD_FROM_SECONDS = 60
const UNITS = [
  ["day", 86_400],
  ["hour", 3600],
  ["minute", 60],
]

/** How wrong the clock is that is `ahead` by so many seconds, negative for behind; "" for a good one. */
export function clockNote(ahead, t, locale) {
  const off = Math.abs(ahead || 0)
  if (off < TOLD_FROM_SECONDS) return ""
  const [unit, seconds] = UNITS.find(([, length]) => off >= 2 * length) || UNITS.at(-1)
  const written = new Intl.NumberFormat(locale, { style: "unit", unit, unitDisplay: "long" })
  const time = written.format(Math.round(off / seconds))
  return t(ahead > 0 ? "machine.clockAhead" : "machine.clockBehind", { time })
}
