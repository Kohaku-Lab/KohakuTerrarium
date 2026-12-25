/**
 * What an answer of the keeper changed in a creature, piece by piece as its page shows
 * them. `before` and `now` are `{ config, prompts }`; `before.files` has the other files
 * that differ, as `{ path: { before, now } }`. A piece is "who", "wakes", "model", "gives",
 * a part as `tools:read`, or "rest" for what the page does not show.
 */

import { same } from "@/features/studio/raise/anatomy/draft"
import { isWaker, skillOf } from "@/features/studio/design/kinds"

export const KEYS = {
  who: ["description", "system_prompt", "system_prompt_file", "prompt_mode", "base_config"],
  model: ["controller", "llm_profile", "model", "provider"],
  gives: ["output", "output_wiring"],
}
export const LISTS = {
  tools: "tools",
  subagents: "subagents",
  plugins: "plugins",
  servers: "mcp_servers",
}
// The name goes with the folder and is changed at the top of the page.
export const ELSEWHERE = [
  "name",
  "triggers",
  "skills",
  ...Object.values(LISTS),
  ...Object.values(KEYS).flat(),
]

export const partId = (kind, name) => `${kind}:${name}`
export const isPartId = (id) => id.includes(":") || id === "rest"

const listOf = (config, key) => (config?.[key] || []).filter((one) => !isWaker(one))
export const wakersOf = (config) => (config?.tools || []).filter(isWaker)
const byName = (list) => new Map(list.map((one) => [one?.name || one, one]))
const union = (...tables) => [...new Set(tables.flatMap((one) => Object.keys(one || {})))]
const bare = (path) => String(path || "").replace(/^(\.\/|@\/)/, "")

/** The part whose code is in `file`, seen in the configs before and now. */
export function partOfFile(file, configs) {
  if (skillOf(file)) return partId("skills", skillOf(file))
  for (const config of configs)
    for (const [kind, key] of Object.entries(LISTS)) {
      const found = listOf(config, key).find((one) => bare(one?.module) === bare(file))
      if (found) return partId(kind, found.name)
    }
  return "rest"
}

/** The changed pieces as `Map(id, files)`, with those of its files that are neither config nor prompt. */
export function changedUnits(before, now) {
  const found = new Map()
  if (!before || !now) return found
  const [old, fresh] = [before.config || {}, now.config || {}]
  const add = (id, file) => found.set(id, [...(found.get(id) || []), ...(file ? [file] : [])])

  for (const [id, keys] of Object.entries(KEYS))
    if (keys.some((key) => !same(old[key], fresh[key]))) add(id)
  if (!same(old.triggers, fresh.triggers) || !same(wakersOf(old), wakersOf(fresh))) add("wakes")
  for (const [kind, key] of Object.entries(LISTS)) {
    const [was, is] = [old, fresh].map((config) => byName(listOf(config, key)))
    for (const name of new Set([...was.keys(), ...is.keys()]))
      if (!same(was.get(name), is.get(name))) add(partId(kind, name))
  }
  const [had, has] = [old.skills || [], fresh.skills || []]
  for (const name of new Set([...had, ...has]))
    if (had.includes(name) !== has.includes(name)) add(partId("skills", name))
  for (const file of union(before.prompts, now.prompts))
    if (!same(before.prompts?.[file], now.prompts?.[file]))
      add(skillOf(file) ? partId("skills", skillOf(file)) : "who")
  if (union(old, fresh).some((key) => !ELSEWHERE.includes(key) && !same(old[key], fresh[key])))
    add("rest")
  for (const file of Object.keys(before.files || {})) add(partOfFile(file, [old, fresh]), file)
  return found
}

/** `list` with the entry `name` as it was in `was`, in its place; an entry that was not there goes. */
function withEntry(list, was, name) {
  const old = was.find((one) => (one?.name || one) === name)
  const at = list.findIndex((one) => (one?.name || one) === name)
  if (at < 0) return old === undefined ? list : [...list, old]
  return old === undefined ? list.toSpliced(at, 1) : list.toSpliced(at, 1, old)
}

/**
 * What to write so that the pieces `ids` are as they were: `config` as a table of the keys
 * that change (undefined takes one away), `prompts` likewise, and `files` to restore.
 * `undo(before, file)` gives the text a prompt file goes back to.
 */
export function takenBack(ids, before, now, undo = (text) => text) {
  const [old, fresh] = [before.config || {}, now.config || {}]
  const changed = changedUnits(before, now)
  const config = {}
  const prompts = {}
  const files = []
  const current = (key) => (key in config ? config[key] : fresh[key]) || []
  const put = (key, list) => (config[key] = list.length ? list : undefined)
  for (const id of ids) {
    files.push(...(changed.get(id) || []))
    const [kind, ...rest] = id.split(":")
    const name = rest.join(":")
    if (KEYS[id]) {
      for (const key of KEYS[id]) if (!same(old[key], fresh[key])) config[key] = old[key]
    } else if (id === "wakes") {
      config.triggers = old.triggers
      put("tools", [...listOf({ tools: current("tools") }, "tools"), ...wakersOf(old)])
    } else if (id === "rest") {
      for (const key of union(old, fresh))
        if (!ELSEWHERE.includes(key) && !same(old[key], fresh[key])) config[key] = old[key]
    } else if (LISTS[kind]) {
      put(LISTS[kind], withEntry(current(LISTS[kind]), old[LISTS[kind]] || [], name))
    } else if (kind === "skills") {
      put("skills", withEntry(current("skills"), old.skills || [], name))
    }
    for (const file of union(before.prompts, now.prompts)) {
      const mine = kind === "skills" ? skillOf(file) === name : id === "who" && !skillOf(file)
      if (mine && !same(before.prompts?.[file], now.prompts?.[file]))
        prompts[file] = undo(before.prompts?.[file], file)
    }
  }
  for (const key of Object.keys(config)) if (same(config[key], fresh[key])) delete config[key]
  return { config, prompts, files }
}
