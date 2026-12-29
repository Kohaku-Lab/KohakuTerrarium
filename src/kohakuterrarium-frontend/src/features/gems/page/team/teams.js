/** Who works for a Gems: the creatures of its own session, and each session it began. */

import { elsewhere } from "@/state/sessions/members/creatures"

/** What a creature of the session `row` does now, as `CreatureMark` takes it. */
function stateOf(row, creature) {
  const { name, turn } = creature
  if ((row.parts_away || []).includes(elsewhere(creature))) return "away"
  if (row.waiting?.includes(name)) return "waiting"
  if (creature.running === false) return "stopped"
  if (turn?.outage) return "outage"
  if (turn?.state === "running") return "processing"
  return row.questions?.some((one) => one.creature === name) ? "asked" : "idle"
}

function teamOf(row, members, own) {
  const shown = members.map((creature) => ({ creature, state: stateOf(row, creature) }))
  const has = (...states) => shown.some((one) => states.includes(one.state))
  const ends = members.map(({ turn }) => Date.parse(turn?.ended_at || "") || 0)
  const state = has("waiting", "asked")
    ? "waits"
    : has("processing", "outage")
      ? "works"
      : ends.some(Boolean)
        ? "done"
        : "idle"
  return { id: row.runtime_id, own, row, members: shown, state, endedAt: Math.max(0, ...ends) }
}

/**
 * The teams of the Gems `name`, whose `session` has its own creature under the id `creature`:
 * `[{ id, own, row, members: [{ creature, state }], state, endedAt }]`, `state` being "waits"
 * for the user, "works", "done" or "idle", and `endedAt` in ms.
 */
export function teamsOf(rows, { name, session, creature }) {
  return rows
    .filter((row) => row.is_live)
    .flatMap((row) => {
      if (session && row.runtime_id === session) {
        const others = row.creatures.filter((one) => one.creature_id !== creature)
        return others.length ? [teamOf(row, others, true)] : []
      }
      return row.started_by === name && row.creatures.length
        ? [teamOf(row, row.creatures, false)]
        : []
    })
}

const ORDER = ["waits", "works", "done", "idle"]

/** Those worth a row now, who waits for the user first: at work, waiting, or done `since` then; its own always. */
export const teamsNow = (teams, since) =>
  teams
    .filter(
      ({ own, state, endedAt }) =>
        own || ["waits", "works"].includes(state) || (state === "done" && endedAt >= since),
    )
    .sort((a, b) => ORDER.indexOf(a.state) - ORDER.indexOf(b.state))
