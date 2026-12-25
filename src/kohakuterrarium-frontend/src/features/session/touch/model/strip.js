/** The conversations of a session as tabs in the strip, and what lies outside its visible part. Pure functions. */

import { conversationRows } from "@/features/session/model/phone/phoneModel"
import { creatureState } from "@/state/sessions/members/creatures"
import { markOf } from "@/state/waiting/asks"

/**
 * Every conversation with what its tab shows; `waiting` holds the names of the creatures that
 * stand still for the user, `asked` of those with a question left open. `mark` is that of a creature.
 */
export function stripTabs(instance, chat, waiting = [], asked = []) {
  return conversationRows(instance, chat).map((row) => {
    if (row.kind !== "creature") return { ...row, waits: false }
    const waits = waiting.includes(row.name)
    const state = creatureState(row.status, row.busy)
    return { ...row, waits, mark: markOf(state, { waits, asked: asked.includes(row.name) }) }
  })
}

/**
 * The running job to show for the session, `{ id, name, tab, startedAt }`, or null:
 * the one that holds others up, else the newest.
 */
export function shownJob(runningJobs = {}) {
  const jobs = Object.entries(runningJobs).map(([id, job]) => ({ id, ...job }))
  const holders = new Set(jobs.map((job) => job.waitingFor?.id))
  const holder = jobs.find((job) => holders.has(job.id) && !job.waitingFor)
  if (holder) return holder
  return jobs.sort((a, b) => (b.startedAt || 0) - (a.startedAt || 0))[0] || null
}
