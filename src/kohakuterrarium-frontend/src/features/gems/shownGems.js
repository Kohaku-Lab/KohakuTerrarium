/** How many Gems the sidebar shows before the rest is folded. */
const FIRST = 5

/** How many rows a list of `count` Gems takes, the line that unfolds the rest among them. */
export const rowsOf = (count) => (count > FIRST + 1 ? FIRST + 1 : Math.max(1, count))

/** The rows to show of a long list: the first ones, and of the rest those that `matter` now. */
export function shownGems(rows, matters) {
  if (rows.length <= FIRST + 1) return rows
  return rows.filter((row, i) => i < FIRST || matters(row))
}
