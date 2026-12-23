/** For `dateText`: the time of day alone, with and without seconds. */
export const CLOCK = { hour: "2-digit", minute: "2-digit" }
export const CLOCK_SECONDS = { ...CLOCK, second: "2-digit" }

/** The language of dates: `shown`, with the browser's region when it speaks that language. */
export function dateLanguage(shown = document.documentElement.lang) {
  const regional = (navigator.languages || []).find((tag) => tag.startsWith(`${shown}-`))
  return (shown && regional) || shown || undefined
}

/** `date` in the language the page is shown in, or in `shown`. */
export function dateText(date, options, shown) {
  return date.toLocaleString(dateLanguage(shown), options)
}
