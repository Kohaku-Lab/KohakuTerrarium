/** The conversations of a session as tabs in the strip, and what lies outside its visible part. Pure functions. */

import { conversationRows } from "@/features/session/model/phone/phoneModel"

/** Every conversation with what its tab shows; `waiting` holds the names of the creatures that wait for the user. */
export function stripTabs(instance, chat, waiting = []) {
  return conversationRows(instance, chat).map((row) => ({
    ...row,
    waits: row.kind === "creature" && waiting.includes(row.name),
  }))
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
