/** The price a user gives a model: dollars for a million tokens, in parts. */

export const PRICE_PARTS = ["input", "cached", "cache_write", "output"]

/** The parts of a saved price for the form, null where there is none. */
export const priceFields = (price) =>
  Object.fromEntries(PRICE_PARTS.map((part) => [part, price?.[part] ?? null]))

/** What is saved of the form; null when nothing is filled in. */
export function priceOf(fields) {
  const given = PRICE_PARTS.filter((part) => fields[part] != null)
  return given.length ? Object.fromEntries(given.map((part) => [part, fields[part]])) : null
}

/** Whether nothing is filled in, or at least what goes in and what comes out. */
export function isWholePrice(fields) {
  const price = priceOf(fields)
  return !price || (price.input != null && price.output != null)
}

/** The place of the price of a model in the settings, for `openSettingsSection`. */
export const pricePlace = (selector) => `model-price:${String(selector || "").split("@", 1)[0]}`
