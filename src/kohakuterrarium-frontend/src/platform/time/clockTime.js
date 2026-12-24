/** The time of day of `seconds` since 1970: `9:05`. */
export function clockTime(seconds) {
  const date = new Date(seconds * 1000)
  return `${date.getHours()}:${String(date.getMinutes()).padStart(2, "0")}`
}
