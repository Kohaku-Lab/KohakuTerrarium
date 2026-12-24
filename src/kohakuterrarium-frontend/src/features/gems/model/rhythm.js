/** What a rhythm costs a day in US dollars, from the price of the model and guessed amounts of tokens. */

/**
 * Guesses in tokens, not measured: what a wake reads anew at its start, its calls,
 * what it reads and writes in them. `job` is a session it starts.
 */
const TURNS = {
  look: { start: 40e3, calls: 3, read: 5e3, out: 800 },
  work: { start: 40e3, calls: 10, read: 25e3, out: 4e3 },
  job: { start: 15e3, calls: 40, read: 70e3, out: 15e3 },
}
/** How many of each a day has. */
const DAYS = {
  patrol: { look: 3, work: 1, job: 0.5 },
  day: { look: 2, work: 3, job: 2 },
  steady: { look: 4, work: 8, job: 6 },
}
export const WAKES = Object.fromEntries(
  Object.entries(DAYS).map(([rhythm, day]) => [rhythm, day.look + day.work]),
)
/** The times of day a rhythm has of its own; `slots` are those of each. */
export const ownTimes = (slots, rhythm) => slots[rhythm] || ["09:00", "21:00"]

/** The fixed times of `rhythm` with these settings: chosen ones belong to the rhythm that is set. */
export const timesOf = (settings, slots, rhythm = settings.rhythm) =>
  rhythm === settings.rhythm && settings.slots.length ? settings.slots : ownTimes(slots, rhythm)

/** The order the setup offers them in. */
export const RHYTHMS = ["patrol", "day", "steady"]

function turnCost({ start, calls, read, out }, price) {
  const again = calls * (start + read / 2) * (price.cached ?? price.input)
  const written = (start + read) * (price.cache_write ?? price.input)
  return (written + again + out * price.output) / 1e6
}

/** US dollars a day with its sessions by a model's `price` per million tokens, or null without one. */
export function costOf(rhythm, price) {
  if (!price) return null
  return Object.entries(DAYS[rhythm]).reduce(
    (sum, [kind, times]) => sum + times * turnCost(TURNS[kind], price),
    0,
  )
}

/** Dollars as one says them of a guess: `12`, `4.3`, `0.08`. */
export function roughly(usd) {
  if (usd >= 10) return String(Math.round(usd))
  return usd >= 0.1 ? usd.toFixed(1) : usd.toFixed(2)
}
