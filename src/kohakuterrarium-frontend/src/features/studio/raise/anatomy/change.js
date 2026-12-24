/**
 * What an answer of the keeper changed in a creature, part by part. `before` and
 * `now` are `{ config, prompts }`; `before.files` has the other files that differ,
 * as `{ path: { before, now } }`.
 */

import { unsavedParts } from "@/features/studio/raise/anatomy/draft"

const isWaker = (tool) => tool?.type === "trigger"
const same = (a, b) => JSON.stringify(a ?? null) === JSON.stringify(b ?? null)

const KEYS = {
  // The name goes with the folder and is changed at the top of the page.
  who: [
    "description",
    "system_prompt",
    "system_prompt_file",
    "prompt_mode",
    "base_config",
    "version",
  ],
  thinks: ["controller", "llm_profile", "model", "provider", "max_messages"],
  does: ["subagents", "mcp_servers"],
  wakes: ["triggers"],
  remembers: ["memory", "history", "compact"],
  habits: ["plugins"],
}
/** Which entries of `tools:` belong to a part. */
const TOOLS = { does: (tool) => !isWaker(tool), wakes: isWaker }

const nameless = ({ name: _name, ...config }) => config

/** The part a file belongs to: the code of a plugin is a habit, any other what it can do. */
function partOfFile(path, configs) {
  const file = path.replace(/^\.\//, "")
  const loads = (one) => String(one?.module || "").replace(/^\.\//, "") === file
  return configs.some((config) => (config?.plugins || []).some(loads)) ? "habits" : "does"
}

/** The settings of a part as lines, one for each value. */
function settingLines(config, part) {
  const lines = []
  const walk = (value, path) => {
    if (value === undefined || value === null) return
    if (Array.isArray(value))
      for (const one of value)
        lines.push(`${path}: ${typeof one === "object" ? JSON.stringify(one) : one}`)
    else if (typeof value === "object")
      for (const key of Object.keys(value).sort()) walk(value[key], path ? `${path}.${key}` : key)
    else lines.push(`${path}: ${value}`)
  }
  for (const key of KEYS[part]) walk(config[key], key)
  if (TOOLS[part]) walk((config.tools || []).filter(TOOLS[part]), "tools")
  return lines.join("\n")
}

/**
 * The changed parts as `Map(id, texts)`, each text `{ name, before, now }` with the
 * whole text on both sides, "" where there was none.
 */
export function changedParts(before, now) {
  const found = new Map()
  if (!before || !now) return found
  const [old, fresh] = [before, now].map((one) => ({
    config: nameless(one.config || {}),
    prompts: one.prompts || {},
  }))
  const add = (id, text) => found.set(id, [...(found.get(id) || []), text])

  for (const id of unsavedParts(old, fresh)) {
    const [from, to] = [settingLines(old.config, id), settingLines(fresh.config, id)]
    found.set(id, from === to ? [] : [{ name: "config.yaml", before: from, now: to }])
  }
  for (const name of new Set([...Object.keys(old.prompts), ...Object.keys(fresh.prompts)]))
    if (!same(old.prompts[name], fresh.prompts[name]))
      add("who", { name, before: old.prompts[name] || "", now: fresh.prompts[name] || "" })
  for (const [path, text] of Object.entries(before.files || {}))
    add(partOfFile(path, [old.config, fresh.config]), {
      name: path,
      before: text.before || "",
      now: text.now || "",
      file: true,
    })
  return found
}

/**
 * What to write so that the part `id` is as it was: `config` as `[key, value]`
 * (undefined takes the key away), `prompts` as `[file, text]` and `files` to restore.
 */
export function takenBack(id, before, now) {
  const [old, fresh] = [before.config || {}, now.config || {}]
  const config = KEYS[id].filter((key) => !same(old[key], fresh[key])).map((key) => [key, old[key]])
  const mine = TOOLS[id]
  if (mine) {
    const [was, is] = [old, fresh].map((one) => (one.tools || []).filter(mine))
    const others = (fresh.tools || []).filter((tool) => !mine(tool))
    const tools = [...was, ...others]
    if (!same(was, is)) config.push(["tools", tools.length ? tools : undefined])
  }
  const prompts =
    id === "who"
      ? Object.entries(before.prompts || {}).filter(
          ([name, text]) => !same(text, now.prompts?.[name]),
        )
      : []
  const files = (changedParts(before, now).get(id) || [])
    .filter((one) => one.file)
    .map((one) => one.name)
  return { config, prompts, files }
}
