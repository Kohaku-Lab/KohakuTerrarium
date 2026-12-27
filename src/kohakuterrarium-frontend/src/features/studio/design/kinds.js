/** What a creature is made of, in the order of its page. `entry` is the kind of an entry of its config. */
export const KINDS = Object.freeze([
  { id: "tools", entry: "tool", icon: "i-carbon-tools" },
  { id: "subagents", entry: "subagent", icon: "i-carbon-bee-bat" },
  { id: "skills", entry: "", icon: "i-carbon-idea" },
  { id: "plugins", entry: "plugin", icon: "i-carbon-plug" },
])
/** MCP servers stand among the tools. */
export const SERVERS = Object.freeze({ id: "servers", entry: "", icon: "i-carbon-network-4" })

export const kindOfPart = (id) => [...KINDS, SERVERS].find((one) => one.id === id) || KINDS[0]

/** They say how far a creature may go, which is chosen where it is set to work. */
const LIMITS = ["budget", "sandbox", "permgate"]

/** Whether a plugin of the catalog is something a creature is made of. */
export const isPart = (plugin) => plugin.listed !== false && !LIMITS.includes(plugin.name)

const SKILLS = "prompts/skills"
export const skillFile = (name) => `${SKILLS}/${name}/SKILL.md`
/** The skill a file of the creature belongs to, or "". */
export const skillOf = (file) => new RegExp(`^${SKILLS}/([^/]+)/`).exec(file)?.[1] || ""

/** Whether an MCP entry has its server on, also as other programs write it. */
export const isServerOn = ({ enabled, disabled }) => enabled ?? !disabled
/** Whether an MCP entry only turns on or off a server that another place describes. */
export const isSwitch = (entry) =>
  "enabled" in (entry || {}) && !["command", "url", "transport", "type"].some((key) => entry[key])

export const isWaker = (tool) => tool?.type === "trigger"
