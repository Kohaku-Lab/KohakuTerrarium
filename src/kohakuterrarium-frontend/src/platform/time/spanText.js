const UNITS = [
  ["day", 86400],
  ["hour", 3600],
  ["minute", 60],
  ["second", 1],
]

/** How long `seconds` are, in words of `locale`: the largest unit and, with `parts` 2, the next one. */
export function spanText(seconds, locale = "en", parts = 1) {
  let left = Math.max(0, Math.floor(seconds || 0))
  const first = UNITS.findIndex(([, size]) => left >= size)
  const said = []
  for (const [unit, size] of UNITS.slice(first < 0 ? -1 : first).slice(0, parts)) {
    const count = Math.floor(left / size)
    left -= count * size
    if (count || !said.length)
      said.push(
        new Intl.NumberFormat(locale, { style: "unit", unit, unitDisplay: "long" }).format(count),
      )
  }
  return said.join(" ")
}
