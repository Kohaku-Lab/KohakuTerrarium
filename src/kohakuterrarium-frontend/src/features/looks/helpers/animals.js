/** The small animals beside a figure: an axolotl for each sub-agent at work, a fish for each command in the background. */

import stills from "../../../../../kohakuterrarium/looks/stills.json"
import described from "@/features/looks/pictures/animals/animals.json"
import axolotl from "@/features/looks/pictures/animals/axolotl.webp?url&no-inline"
import fish from "@/features/looks/pictures/animals/fish.webp?url&no-inline"
import { stillIn } from "@/features/looks/play/still"

const stillOf = (kind) => stillIn({ swim: described[kind] }, stills[kind], "swim").frame

/** Each as `{ms, width, height, still, url}`: `still` is the frame it shows while it does not move. */
export const ANIMALS = {
  axolotl: { ...described.axolotl, still: stillOf("axolotl"), url: axolotl },
  fish: { ...described.fish, still: stillOf("fish"), url: fish },
}

/**
 * Which picture of a loop of `ms` an animal shows at `now`, and how long still. It is `part` (0 to 1)
 * of the loop ahead, by whole pictures: two of a kind do not beat in step, but change at the same
 * moments, so that the window is drawn once for all of them.
 */
export function swims(ms, now, part) {
  let left = now % ms.reduce((sum, each) => sum + each, 0)
  let at = 0
  while (left >= ms[at]) left -= ms[at++]
  return { cell: (at + Math.floor(part * ms.length)) % ms.length, lasts: ms[at] - left }
}

/** How many of each kind are drawn; the rest is a number. */
export const DRAWN = 3

/** Between two animals of a row, in px. */
export const BETWEEN = 6
/** How tall a fish is beside an axolotl. */
export const FISH = 0.8
// The number of those that are not drawn.
const MORE = 26
// Smaller ones cannot be told apart.
const LEAST = 16

/** The width in px of `subagents` axolotls and `commands` fishes in a row of `height`. */
export function rowWidth({ subagents, commands }, height) {
  const drawn = (count, { width, height: tall }, high) =>
    Math.min(count, DRAWN) * Math.round((width / tall) * high) + (count > DRAWN ? MORE : 0)
  const parts = [subagents, commands].reduce((n, c) => n + Math.min(c, DRAWN + 1), 0)
  const animals =
    drawn(subagents, ANIMALS.axolotl, height) +
    drawn(commands, ANIMALS.fish, Math.round(height * FISH))
  return animals + Math.max(0, parts - 1) * BETWEEN
}

/** The height up to `height` at which a row of so many has room in `room` px, 0 where they would get too small. */
export function rowHeight(counts, height, room) {
  let high = height
  while (high >= LEAST && rowWidth(counts, high) > room) high -= 1
  return high >= LEAST ? high : 0
}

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
