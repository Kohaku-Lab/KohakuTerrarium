/**
 * Pure model-picking helpers of the phone model sheet: parse and build
 * `provider/name[@group=option,…]` selectors, group the model inventory by
 * provider, list one provider's presets and find the entry a selector names.
 * Inventory rows are {provider | login_provider, name, model, available,
 * is_default, variation_groups}.
 */

import { alsoOf } from "@/features/models/inventory/companies"
import { byFamily } from "@/features/models/inventory/modelOrder"
import { findEntry, parseSelector, providerOf } from "@/features/models/named/selector"

export { findEntry, parseSelector, providerOf }

/** The selector for a pick; variation groups sorted, empty options dropped. */
export function buildSelector(provider, name, selections = {}) {
  if (!name) return ""
  const base = provider ? `${provider}/${name}` : name
  const parts = Object.entries(selections)
    .filter(([, option]) => option)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([group, option]) => `${group}=${option}`)
  return parts.length ? `${base}@${parts.join(",")}` : base
}

const matches = (m, query) =>
  !query ||
  [m.name, m.model, providerOf(m), m.provider_title, alsoOf(providerOf(m))]
    .join(" ")
    .toLowerCase()
    .includes(query)
const byFront = (a, b) => Number(b.front !== false) - Number(a.front !== false)
const byAvailability = (a, b) => Number(!!b.available) - Number(!!a.available)

/** Providers with a model matching `query`: {name, count, available}, available first, then by name. */
export function providerList(models, query = "") {
  const q = query.trim().toLowerCase()
  const map = new Map()
  for (const m of models || []) {
    if (!matches(m, q)) continue
    const name = providerOf(m)
    const entry = map.get(name) || { name, title: m.provider_title, count: 0, available: false }
    entry.count += 1
    entry.available = entry.available || !!m.available
    map.set(name, entry)
  }
  return [...map.values()].sort((a, b) => byAvailability(a, b) || a.name.localeCompare(b.name))
}

/** One provider's presets matching `query`, available first, then the recommended ones. */
export function presetsFor(models, provider, query = "") {
  const q = query.trim().toLowerCase()
  const found = (models || []).filter((m) => providerOf(m) === provider && matches(m, q))
  return byFamily(found).sort((a, b) => byAvailability(a, b) || byFront(a, b))
}

/** Variation groups of an entry as [{name, options}]. */
export function variationGroups(entry) {
  return Object.entries(entry?.variation_groups || {}).map(([name, options]) => ({
    name,
    options: Object.keys(options || {}),
  }))
}

/** `selections` without options the entry does not offer. */
export function keepOffered(entry, selections) {
  const groups = entry?.variation_groups || {}
  return Object.fromEntries(
    Object.entries(selections || {}).filter(([g, o]) => groups[g]?.[o] !== undefined),
  )
}
