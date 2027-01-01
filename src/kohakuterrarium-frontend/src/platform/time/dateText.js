/** For `dateText`: the time of day alone, with and without seconds. */
export const CLOCK = { hour: "2-digit", minute: "2-digit" }
export const CLOCK_SECONDS = { ...CLOCK, second: "2-digit" }

/** The language of dates: `shown`, with the browser's region when it speaks that language. */
export function dateLanguage(shown = document.documentElement.lang) {
  const regional = (navigator.languages || []).find((tag) => tag.startsWith(`${shown}-`))
  return (shown && regional) || shown || undefined
}

// A format is slow to make and quick to use, and a list of rows asks for the same few.
const formats = new Map()
const DAY = { year: "numeric", month: "numeric", day: "numeric" }
const WHOLE = { ...DAY, hour: "numeric", minute: "numeric", second: "numeric" }
// Options that name something to show; without one of them date and time are shown whole.
const SHOWS = [
  ...Object.keys(WHOLE),
  "weekday",
  "dayPeriod",
  "fractionalSecondDigits",
  "dateStyle",
  "timeStyle",
]

function formatOf(language, options = {}) {
  // The offset changes when the computer comes to another time zone.
  const key = `${language} ${new Date().getTimezoneOffset()} ${JSON.stringify(options)}`
  let format = formats.get(key)
  if (!format) {
    const some = SHOWS.some((part) => options[part] !== undefined)
    format = new Intl.DateTimeFormat(language, some ? options : { ...options, ...WHOLE })
    formats.set(key, format)
  }
  return format
}

/** Options of `dateText` for the day of something past: its year only when it is another one and eleven months or more ago. */
export function dayShown(date, now = new Date()) {
  const day = { month: "short", day: "numeric" }
  const far = new Date(now.getFullYear(), now.getMonth() - 11, now.getDate())
  const near = date > far || date.getFullYear() === now.getFullYear()
  return near ? day : { ...day, year: "numeric" }
}

/** `date` in the language the page is shown in, or in `shown`. */
export function dateText(date, options, shown) {
  if (Number.isNaN(date.getTime())) return String(date)
  return formatOf(dateLanguage(shown), options).format(date)
}
