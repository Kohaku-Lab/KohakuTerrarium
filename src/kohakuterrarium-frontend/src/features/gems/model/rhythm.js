/** What a rhythm costs a day in US dollars, sessions included: guesses from list prices, not measured. */

const GUESSES = [
  { fits: /opus[-_. ]?5[-.]6/i, name: "Opus 5.6", day: 4.3, patrol: 1.9, steady: 11.9 },
  { fits: /sonnet[-_. ]?5[-.]6/i, name: "Sonnet 5.6", day: 2.2, patrol: 0.9, steady: 6.0 },
]
export const WAKES = { day: 5, patrol: 4, steady: 12 }
/** The order the setup offers them in. */
export const RHYTHMS = ["patrol", "day", "steady"]

/** `{name, usd}` for a model there is a guess for, else null. */
export function costOf(rhythm, model) {
  const guess = GUESSES.find((one) => one.fits.test(model || ""))
  return guess ? { name: guess.name, usd: guess[rhythm] } : null
}
