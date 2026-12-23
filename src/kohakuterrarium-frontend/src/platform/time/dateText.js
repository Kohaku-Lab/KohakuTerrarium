/** `date` in the language the page is shown in, with the browser's region when it speaks that language. */
export function dateText(date, options) {
  const shown = document.documentElement.lang
  const regional = (navigator.languages || []).find((tag) => tag.startsWith(`${shown}-`))
  return date.toLocaleString((shown && regional) || shown || undefined, options)
}
