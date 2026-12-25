/** What a creature comes to while its page holds changes that are not saved. */

import { SCHEDULE, timeOf } from "./schedule"

const named = (list) => (list || []).map((one) => (typeof one === "string" ? one : one?.name))
/** A setting as text, its keys in one order. */
export const settingText = (value) =>
  JSON.stringify(value ?? null, (_, one) =>
    one && typeof one === "object" && !Array.isArray(one)
      ? Object.fromEntries(Object.entries(one).sort(([a], [b]) => (a < b ? -1 : 1)))
      : one,
  )
/** Whether two settings say the same; the order of keys says nothing. */
export const same = (a, b) => settingText(a) === settingText(b)
const isWaker = (tool) => tool?.type === "trigger"
const isOn = (block) => block !== false && block?.enabled !== false

const triggerFacts = (one) => {
  const given = { ...one, ...(one.options || {}) }
  const { interval, channel } = given
  const times = [...SCHEDULE, "days"]
    .filter((key) => given[key] != null)
    .map((key) => [key, key === "daily_at" ? timeOf({ daily_at: given[key] }).value : given[key]])
  return {
    type: one.type || "",
    name: one.name || "",
    interval: interval ?? null,
    channel: channel ?? null,
    prompt: one.prompt || "",
    ...Object.fromEntries(times),
  }
}

/** `all` as the draft has it: what comes from the base stays, in its place. */
function names(all, saved, draft) {
  const mine = new Set(saved)
  const now = new Set(draft)
  const kept = (all || []).filter((name) => now.has(name) || !mine.has(name))
  return [...new Set([...kept, ...draft])].filter(Boolean)
}

function triggers(all, saved, draft) {
  const mine = (saved || []).map(triggerFacts)
  const inherited = (all || []).filter(
    (one) => !mine.some((other) => same(other, triggerFacts(one))),
  )
  return [...inherited, ...(draft || []).map(triggerFacts)]
}

/**
 * The facts of `effective`, which the server reads from the saved files, with the
 * changes between the configs `saved` and `draft`. A creature whose base cannot be
 * read has only what its own config says.
 */
export function withDraft(effective, saved, draft) {
  const known = effective && !effective.error
  const all = known ? effective : {}
  const before = known ? saved || {} : {}
  const config = draft || {}
  const list = (key, keep = () => true) =>
    names(
      all[key],
      named((before[key] || []).filter(keep)),
      named((config[key] || []).filter(keep)),
    )

  const wakers = names(
    all.wakers,
    named((before.tools || []).filter(isWaker)),
    named((config.tools || []).filter(isWaker)),
  )
  const tools = list("tools")
  const written = [
    ...(all.own_tools || []),
    ...(config.tools || [])
      .filter((one) => one?.type === "custom")
      .map(({ name }) => ({ name, description: "" })),
  ]
  const effort = (one) => one.controller?.reasoning_effort
  return {
    ...all,
    tools,
    wakers,
    own_tools: written.filter(
      (one, at) =>
        tools.includes(one.name) && written.findIndex((other) => other.name === one.name) === at,
    ),
    subagents: list("subagents"),
    plugins: list("plugins"),
    plugin_options: {
      ...all.plugin_options,
      ...Object.fromEntries(
        (config.plugins || [])
          .filter((one) => one?.name)
          .map((one) => [one.name, one.options || {}]),
      ),
    },
    mcp_servers: list("mcp_servers"),
    triggers:
      known && same(before.triggers, config.triggers)
        ? all.triggers || []
        : triggers(all.triggers, before.triggers, config.triggers),
    reasoning_effort:
      (same(effort(before), effort(config)) ? all.reasoning_effort : effort(config)) || "",
    remembers: same(before.memory, config.memory) ? (all.remembers ?? true) : isOn(config.memory),
    compacts: same(before.compact, config.compact) ? (all.compacts ?? true) : isOn(config.compact),
  }
}

const pick = (keys) => (config) => keys.map((key) => config[key])

/** What of a config each part shows. */
const READS = {
  who: pick([
    "name",
    "description",
    "system_prompt",
    "system_prompt_file",
    "prompt_mode",
    "base_config",
    "version",
  ]),
  thinks: pick(["controller", "llm_profile", "model", "provider", "max_messages"]),
  does: (config) => [
    (config.tools || []).filter((one) => !isWaker(one)),
    config.subagents,
    config.mcp_servers,
  ],
  wakes: (config) => [(config.tools || []).filter(isWaker), config.triggers],
  remembers: pick(["memory", "history", "compact"]),
  habits: pick(["plugins"]),
}

/** The ids of the parts in which `draft` differs from `saved`, both `{ config, prompts }`. */
export function unsavedParts(saved, draft) {
  if (!saved || !draft) return new Set()
  const found = Object.entries(READS)
    .filter(([, read]) => !same(read(saved.config || {}), read(draft.config || {})))
    .map(([id]) => id)
  if (!same(saved.prompts, draft.prompts)) found.push("who")
  return new Set(found)
}
