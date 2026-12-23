/** What a rhythm costs a day in US dollars, from the price of the model and guessed amounts of tokens. */

import { priceFor } from "@/components/session-v2/model/settings/settingsModel"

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
/** Text that goes into the cache costs this much more than plain input. */
const CACHE_WRITE = 1.25

export const WAKES = Object.fromEntries(
  Object.entries(DAYS).map(([rhythm, day]) => [rhythm, day.look + day.work]),
)
/** The order the setup offers them in. */
export const RHYTHMS = ["patrol", "day", "steady"]

function turnCost({ start, calls, read, out }, price) {
  const again = calls * (start + read / 2) * (price.cached ?? price.in)
  return ((start + read) * price.in * CACHE_WRITE + again + out * price.out) / 1e6
}

/** US dollars a day with its sessions, or null when KT does not know the price of `model`. */
export function costOf(rhythm, model) {
  const price = priceFor(model || "")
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
