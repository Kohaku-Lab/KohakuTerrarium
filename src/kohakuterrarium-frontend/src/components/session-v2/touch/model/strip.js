/** The conversations of a session as tabs in the strip, and what lies outside its visible part. Pure functions. */

import { conversationRows } from "@/components/session-v2/model/phone/phoneModel"

/** Every conversation with what its tab shows; `waiting` holds the names of the creatures that wait for the user. */
export function stripTabs(instance, chat, waiting = []) {
  return conversationRows(instance, chat).map((row) => ({
    ...row,
    waits: row.kind === "creature" && waiting.includes(row.name),
  }))
}

/**
 * The most urgent mark among the tabs cut off on each side: "waits", "unread"
 * or "". `boxes` are `{ left, right }` of the tabs, in the strip's own scroll
 * coordinates, `view` its visible part.
 */
export function hiddenMarks(tabs, boxes, view) {
  const marks = { left: "", right: "" }
  tabs.forEach((tab, i) => {
    const box = boxes[i]
    if (!box) return
    const middle = (box.left + box.right) / 2
    const side = middle < view.left ? "left" : middle > view.right ? "right" : ""
    if (!side) return
    if (tab.waits) marks[side] = "waits"
    else if (tab.unread && !marks[side]) marks[side] = "unread"
  })
  return marks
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
