/**
 * How many creatures may live below one, as the server tells it: `limit` for a
 * creature, `first` and `ratio` for its whole line; null is unlimited. Pure.
 */

export const UNLIMITED = "unlimited"
export const COUNTS = [0, 4, 8, 16, 32, 64]
export const RATIOS = [0, 0.25, 0.5, 0.75, 1]

export const asOption = (limit) =>
  limit === null || limit === UNLIMITED ? UNLIMITED : String(limit)
export const fromOption = (option) => (option === UNLIMITED ? option : Number(option))

/** The offered numbers as options, with the current one among them. */
export function optionsFor(offered, current) {
  const numbers = new Set(typeof current === "number" ? [...offered, current] : offered)
  return [...numbers].sort((a, b) => a - b).map(String)
}

/** The limits of the generations one after another, up to the first 0 or repeat. */
export function byGeneration(first, ratio) {
  if (typeof first !== "number") return []
  const found = []
  for (let n = 0; n < 12; n += 1) {
    // The small addend keeps 10 * 0.1 and the like at the whole number.
    const limit = Math.floor(first * ratio ** n + 1e-9)
    found.push(limit)
    if (!limit || (n && limit === found[n - 1] && ratio === 1)) break
  }
  return found
}

/** Add to each creature how many live `below` it and whether its limit makes it `full`. */
export function countTeams(creatures) {
  const byId = new Map(creatures.map((c) => [c.id, c]))
  for (const c of creatures) c.below = 0
  for (const c of creatures) {
    const seen = new Set([c.id])
    let above = byId.get(c.parentId)
    while (above && !seen.has(above.id)) {
      seen.add(above.id)
      above.below += 1
      above = byId.get(above.parentId)
    }
  }
  for (const c of creatures) c.full = !!c.spawn?.limit && c.below >= c.spawn.limit
}
