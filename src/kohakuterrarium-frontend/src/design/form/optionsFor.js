/** The offered numbers as options, with the current one among them. */
export function optionsFor(offered, current) {
  const numbers = new Set(typeof current === "number" ? [...offered, current] : offered)
  return [...numbers].sort((a, b) => a - b).map(String)
}
