/**
 * What tokens, pictures and videos cost, as the server works it out for a
 * call, a turn, a sub-agent or a session. The numbers add up:
 *
 * - `cost_usd`: what everything with a known price costs by API
 * - `covered_usd`: the part of it a subscription pays
 * - `covered_tokens`: tokens a subscription pays, priced or not
 * - `unpriced_tokens`: tokens of models without a known price
 * - `pictures`, `videos`: how many were made
 * - `covered_media`: pictures and videos a subscription pays, priced or not
 * - `unpriced_media`: pictures and videos without a known price
 */

export const COST_FIELDS = [
  "cost_usd",
  "covered_usd",
  "covered_tokens",
  "unpriced_tokens",
  "pictures",
  "videos",
  "covered_media",
  "unpriced_media",
]

export const noCost = () => Object.fromEntries(COST_FIELDS.map((name) => [name, 0]))

/** Whether `record` says anything about its cost. */
export const hasCost = (record) =>
  record?.cost_usd != null || COST_FIELDS.some((name) => record?.[name])

/** The cost `record` carries; without one, its `tokens` have no known price. */
export function costIn(record, tokens = 0) {
  if (!hasCost(record)) return { ...noCost(), unpriced_tokens: Number(tokens) || 0 }
  return Object.fromEntries(COST_FIELDS.map((name) => [name, Number(record[name]) || 0]))
}

/** How many pictures and videos are in a cost. */
export const madeMedia = (cost) => (cost?.pictures || 0) + (cost?.videos || 0)

export function sumCosts(costs) {
  const total = noCost()
  for (const cost of costs) for (const name of COST_FIELDS) total[name] += cost?.[name] || 0
  return total
}

/** `{prompt, completion, cached, total, cost}` of several such records together. */
export function sumUsage(records) {
  const sum = (field) => records.reduce((n, one) => n + (one[field] || 0), 0)
  const tokens = ["prompt", "completion", "cached", "total"].map((name) => [name, sum(name)])
  return { ...Object.fromEntries(tokens), cost: sumCosts(records.map((one) => one.cost)) }
}

/** What is left of the usage `whole` without its `part`. */
export function usageWithout(whole, part) {
  const less = (a, b) => Math.max(0, (a || 0) - (b || 0))
  const tokens = ["prompt", "completion", "cached", "total"].map((name) => [
    name,
    less(whole[name], part[name]),
  ])
  const cost = COST_FIELDS.map((name) => [name, less(whole.cost?.[name], part.cost?.[name])])
  return { ...Object.fromEntries(tokens), cost: Object.fromEntries(cost) }
}

/** Dollars that are to pay: a subscription pays the rest. */
export const toPay = (cost) => Math.max(0, cost.cost_usd - cost.covered_usd)

/**
 * How a cost is said: `main` is the amount, "subscription" or "unknown";
 * `notes` are the lines in small under it, first the pictures and videos.
 */
export function costParts(cost) {
  const pay = toPay(cost)
  // Less than a hundred-millionth of a dollar is what adding fractions leaves.
  const paid = pay > 1e-8
  const covered = cost.covered_tokens || cost.covered_media
  const main = paid
    ? { kind: "amount", usd: pay }
    : covered
      ? { kind: "subscription" }
      : cost.unpriced_tokens || cost.unpriced_media
        ? { kind: "unknown" }
        : { kind: "amount", usd: 0 }
  const notes = ["pictures", "videos"]
    .filter((kind) => cost[kind])
    .map((kind) => ({ kind, n: cost[kind] }))
  if (cost.covered_usd) notes.push({ kind: paid ? "coveredToo" : "byApi", usd: cost.covered_usd })
  else if (covered && paid) notes.push({ kind: "coveredUnpriced" })
  if (cost.unpriced_tokens && main.kind !== "unknown")
    notes.push({ kind: "unpriced", tokens: cost.unpriced_tokens })
  if (cost.unpriced_media && main.kind !== "unknown")
    notes.push({ kind: "unpricedMedia", n: cost.unpriced_media })
  return { main, notes }
}
