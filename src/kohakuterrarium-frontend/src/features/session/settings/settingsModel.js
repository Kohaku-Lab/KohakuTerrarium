/**
 * Pure helpers of the v2 Settings tab: its sections, which creature a
 * per-creature section targets, model option ids, token formatting and
 * the cost estimate for known model prices.
 */

/** Settings sections, in nav order, by group (`labelKey` is a Settings-tab string). */
export const SETTINGS_GROUPS = [
  {
    id: "agent",
    labelKey: "set.group.agent",
    sections: [
      { id: "model", icon: "i-carbon-chip", keywords: ["llm", "provider"] },
      { id: "modules", icon: "i-carbon-tools", keywords: ["tools", "plugins", "mcp"] },
      { id: "workspace", icon: "i-carbon-folder", keywords: ["directory", "cwd", "path"] },
      { id: "env", icon: "i-carbon-cloud", keywords: ["environment", "variables", "pwd"] },
    ],
  },
  {
    id: "activity",
    labelKey: "set.group.activity",
    sections: [
      {
        id: "triggers",
        icon: "i-carbon-event",
        keywords: ["timer", "schedule", "events", "check", "remind", "phone", "nfc"],
      },
      { id: "cost", icon: "i-carbon-currency-dollar", keywords: ["tokens", "usage", "price"] },
    ],
  },
  {
    id: "packages",
    labelKey: "set.group.packages",
    sections: [
      { id: "extensions", icon: "i-carbon-cube", keywords: ["packages", "creatures", "plugins"] },
    ],
  },
]

/** Creature names of a session, privileged first. */
export function creatureNames(instance) {
  const creatures = instance?.creatures || []
  const first = creatures.filter((c) => c.is_root || c.is_privileged)
  const rest = creatures.filter((c) => !first.includes(c))
  return [...first, ...rest].map((c) => c.name)
}

/**
 * The creature a per-creature section starts on: the creature whose
 * conversation is open in chat (the "root" tab means `rootName`), else the
 * first (privileged) creature.
 */
export function defaultTarget(instance, activeTab, rootName = null) {
  const names = creatureNames(instance)
  const name = activeTab === "root" && rootName ? rootName : activeTab
  if (name && !name.startsWith("ch:") && names.includes(name)) return name
  return names[0] || null
}

/** `provider/name` id of a model catalog entry. */
export function modelId(model) {
  return `${model?.provider || model?.login_provider || ""}/${model?.name || ""}`
}

/** Model name without provider prefix or `@variation` suffix. */
export function bareModelName(id) {
  const base = String(id || "").split("@", 1)[0]
  const slash = base.indexOf("/")
  return slash >= 0 ? base.slice(slash + 1) : base
}

export { formatTokens } from "@/platform/cost/usage"

export { apiErrorDetail as errorText } from "@/platform/api/apiErrors"
