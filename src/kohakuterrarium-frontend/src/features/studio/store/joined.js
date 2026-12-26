/** Two people's changes of one creature put together: what was changed here goes onto what the files say now. */

import { same } from "@/features/studio/raise/anatomy/draft"

/** The lists of a config whose entries have a name of their own. */
const NAMED = ["tools", "subagents", "plugins", "mcp_servers"]

const isTable = (value) => value != null && typeof value === "object" && !Array.isArray(value)

/** A list as a table by name, or null when two entries share one or one has none. */
function byName(list) {
  if (list === undefined) return {}
  if (!Array.isArray(list)) return null
  const names = list.map((one) => one?.name)
  if (names.some((name) => !name) || new Set(names).size < names.length) return null
  return Object.fromEntries(list.map((one) => [one.name, one]))
}

function joinTables(base, mine, fresh, joinOne) {
  const value = {}
  let clash = false
  for (const key of new Set([...Object.keys(fresh), ...Object.keys(mine)])) {
    const one = joinOne(key, base[key], mine[key], fresh[key])
    clash ||= one.clash
    if (one.value !== undefined) value[key] = one.value
  }
  return { value, clash }
}

function joinValue(base, mine, fresh) {
  if (same(mine, base)) return { value: fresh, clash: false }
  if (same(fresh, base) || same(fresh, mine)) return { value: mine, clash: false }
  if (isTable(mine) && isTable(fresh))
    return joinTables(isTable(base) ? base : {}, mine, fresh, (_key, ...three) =>
      joinValue(...three),
    )
  return { value: mine, clash: true }
}

function joinEntry(key, base, mine, fresh) {
  if (same(mine, base)) return { value: fresh, clash: false }
  const lists = NAMED.includes(key) ? [base, mine, fresh].map(byName) : [null]
  if (lists.some((one) => one === null)) return joinValue(base, mine, fresh)
  const { value, clash } = joinTables(...lists, (_name, ...three) => joinValue(...three))
  const entries = Object.values(value)
  return { value: entries.length || fresh || mine ? entries : undefined, clash }
}

/**
 * `mine` was made from `base`, which is `fresh` now, each `{ config, prompts }`: the
 * joined two, and whether both had changed the same thing (`clash`), which is then as here.
 */
export function joined(base, mine, fresh) {
  const config = joinTables(base.config || {}, mine.config || {}, fresh.config || {}, joinEntry)
  const prompts = joinTables(
    base.prompts || {},
    mine.prompts || {},
    fresh.prompts || {},
    (_file, ...three) => joinValue(...three),
  )
  return { config: config.value, prompts: prompts.value, clash: config.clash || prompts.clash }
}
