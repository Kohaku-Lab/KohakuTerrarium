/** What a creature comes to while its page holds changes that are not saved. */

import { RULE } from "@/features/triggers/happenings"
import { isSwitch } from "@/features/studio/design/kinds"
import { SCHEDULE, timeOf } from "@/features/triggers/schedule"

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
  const times = [...SCHEDULE, ...RULE, "days"]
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
  /** What its own parts of a kind say they are for; the code of a new one is not read yet. */
  const own = (key) => {
    const written = [
      ...(all[`own_${key}`] || []),
      ...(config[key] || [])
        .filter((one) => one?.type === "custom")
        .map(({ name, description }) => ({ name, description: description || "" })),
    ]
    const here = list(key)
    return written.filter(
      (one, at) =>
        here.includes(one.name) && written.findIndex((other) => other.name === one.name) === at,
    )
  }
  const effort = (one) => one.controller?.reasoning_effort
  return {
    ...all,
    tools: list("tools"),
    wakers,
    own_tools: own("tools"),
    own_subagents: own("subagents"),
    own_plugins: own("plugins"),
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
    mcp_servers: list("mcp_servers", (one) => !isSwitch(one)),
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
