const STEPS = [
  ["day", 86400000],
  ["hour", 3600000],
  ["minute", 60000],
]

/** How far `time` (ISO text or milliseconds) is from now, in words of `locale`; "" for no time. */
export function relativeTime(time, locale = "en", now = Date.now()) {
  const at = typeof time === "number" ? time : Date.parse(time || "")
  if (!Number.isFinite(at)) return ""
  const distance = at - now
  const minutes = Math.round(Math.abs(distance) / 60000) * 60000
  const [unit, size] = STEPS.find(([, step]) => minutes >= step) || ["second", 0]
  const words = new Intl.RelativeTimeFormat(locale, {
    style: "short",
    numeric: size ? "always" : "auto",
  })
  return words.format(size ? Math.sign(distance) * Math.round(minutes / size) : 0, unit)
}
