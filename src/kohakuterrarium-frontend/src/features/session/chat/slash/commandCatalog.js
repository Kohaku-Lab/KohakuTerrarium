/**
 * How the "/" menu of the session chat lists what a creature offers: groups in
 * display order, the commands of a group with the most used first, and what
 * picking a command does. Pure functions over the live inventory.
 */

/**
 * The built-in commands by group. `takes` says what follows the name: "nothing"
 * (picking runs it), "more" (it can take arguments) or "text" (it needs them).
 */
const GROUPS = [
  {
    id: "talk",
    commands: {
      goal: "more",
      btw: "text",
      compact: "nothing",
      clear: "nothing",
      regen: "nothing",
      edit: "text",
      branch: "more",
      fork: "more",
      "repair-images": "more",
      unsent: "more",
    },
  },
  {
    id: "session",
    commands: {
      status: "nothing",
      jobs: "nothing",
      drives: "more",
      channels: "nothing",
      spawn: "text",
      stop: "more",
      start: "more",
      memory: "more",
      triggers: "nothing",
      exit: "nothing",
    },
  },
  {
    id: "setup",
    commands: {
      model: "more",
      plugin: "more",
      module: "more",
      skill: "more",
      workspace: "more",
      tool_options: "more",
      system_prompt: "nothing",
      env: "more",
      settings: "nothing",
      help: "nothing",
    },
  },
]

const BUILTIN = new Map(
  GROUPS.flatMap(({ id, commands }) =>
    Object.entries(commands).map(([name, takes]) => ({ id, name, takes })),
  ).map(({ id, name, takes }, order) => [name, { group: id, name, takes, order }]),
)
const GROUP_ORDER = ["used", ...GROUPS.map((group) => group.id), "more", "skills"]
const LAST = BUILTIN.size

/** What stands under "Used most" before the user has a habit of their own. */
const STARTERS = ["goal", "btw", "model", "compact", "status"]
const TOP = 5

export const useKey = (entry) => `${entry.type}:${entry.name}`

const isBuiltin = (entry) =>
  entry.source === "builtin" || (entry.name === "goal" && entry.origin === "goal")

/** 0 for the exact name, then exact alias, beginning of either, any other place; null without a match. */
function rank({ name, aliases = [] }, needle) {
  if (!needle) return 0
  const own = name.toLowerCase()
  const others = aliases.map((alias) => alias.toLowerCase())
  if (own === needle) return 0
  if (others.includes(needle)) return 1
  if (own.startsWith(needle)) return 2
  if (others.some((alias) => alias.startsWith(needle))) return 3
  return own.includes(needle) || others.some((alias) => alias.includes(needle)) ? 4 : null
}

/** What the catalog knows of a built-in command, under its name or an older one. */
function lookUp(entry) {
  if (entry.type !== "command" || !isBuiltin(entry)) return null
  const name = [entry.name, ...(entry.aliases || [])].find((known) => BUILTIN.has(known))
  return BUILTIN.get(name) || null
}

function placed(entry, opens) {
  const known = lookUp(entry)
  const group = entry.type === "skill" ? "skills" : known?.group || "more"
  return {
    ...entry,
    group,
    takes: known?.takes || "more",
    order: known?.order ?? LAST,
    opens: known && opens(known.name) ? known.name : null,
  }
}

/** The entries under "Used most": the user's own first, filled up with the starters. */
function topOf(entries, used) {
  const own = entries
    .filter((entry) => used[useKey(entry)])
    .sort((a, b) => used[useKey(b)] - used[useKey(a)])
  const starters = STARTERS.map((name) =>
    entries.find(
      (entry) => entry.type === "command" && entry.name === name && entry.group !== "more",
    ),
  )
  return [...new Set([...own, ...starters.filter(Boolean)])].slice(0, TOP)
}

/**
 * The menu's entries in display order, each with its `group`, the page it
 * `opens` (or null) and what it `takes`. Without `needle` the most used ones stand
 * in a group of their own; with it the groups go by their best match, so the
 * first entry is the best one.
 *
 * `used` maps `useKey` to how often it was used; `opens(name)` tells whether the
 * app has a page or button for a built-in command.
 */
export function arrangeCommands(
  { commands, skills, needle = "" },
  { used = {}, opens = () => false } = {},
) {
  const entries = [...commands, ...skills].map((entry) => placed(entry, opens))
  const count = (entry) => used[useKey(entry)] || 0
  const top = needle ? [] : topOf(entries, used)
  for (const entry of top) entry.group = "used"
  const found = entries
    .map((entry) => ({ entry, rank: rank(entry, needle) }))
    .filter((row) => row.rank !== null)
  const best = {}
  for (const row of found)
    best[row.entry.group] = Math.min(row.rank, best[row.entry.group] ?? Infinity)
  return found
    .sort(
      (a, b) =>
        best[a.entry.group] - best[b.entry.group] ||
        GROUP_ORDER.indexOf(a.entry.group) - GROUP_ORDER.indexOf(b.entry.group) ||
        a.rank - b.rank ||
        top.indexOf(a.entry) - top.indexOf(b.entry) ||
        count(b.entry) - count(a.entry) ||
        a.entry.order - b.entry.order ||
        a.entry.name.localeCompare(b.entry.name),
    )
    .map((row) => row.entry)
}

/**
 * What picking `entry` does while `typed` stands in the box: "open" its page,
 * "run" it at once, or "fill" in its name for the user to go on writing.
 */
export function pickOutcome(entry, typed) {
  if (entry.type !== "command") return "fill"
  if (entry.opens) return "open"
  if (entry.takes === "nothing") return "run"
  const written = typed.trim().replace(/^\//, "").toLowerCase()
  const whole = [entry.name, ...(entry.aliases || [])].some(
    (name) => name.toLowerCase() === written,
  )
  return whole && entry.takes === "more" ? "run" : "fill"
}
