/** The small animals beside a figure: an axolotl for each sub-agent at work, a fish for each command in the background. */

import described from "@/features/looks/pictures/animals/animals.json"
import axolotl from "@/features/looks/pictures/animals/axolotl.webp?url&no-inline"
import fish from "@/features/looks/pictures/animals/fish.webp?url&no-inline"

export const ANIMALS = {
  axolotl: { ...described.axolotl, url: axolotl },
  fish: { ...described.fish, url: fish },
}

/** How many of each kind are drawn; the rest is a number. */
export const DRAWN = 3

/** The animal of a running job: an axolotl for a sub-agent, a fish for a command in the background, else none. */
export function helperKind({ type, background }) {
  if (type === "subagent") return "axolotl"
  return background ? "fish" : ""
}

/**
 * What the creature of chat tab `tab` has running, as `{subagents, commands}`:
 * the sub-agents and the commands in the background as `{id, name}`, oldest first.
 * `running` is the chat store's `runningJobs`.
 */
export function helpersOf(running, tab) {
  const own = Object.entries(running || {})
    .filter(([, job]) => job?.tab === tab)
    .sort(([, a], [, b]) => (a.startedAt || 0) - (b.startedAt || 0))
  const those = (animal) =>
    own
      .filter(
        ([, job]) =>
          helperKind({ type: job.type, background: job.promotable === false }) === animal,
      )
      .map(([id, { name }]) => ({ id, name }))
  return { subagents: those("axolotl"), commands: those("fish") }
}
