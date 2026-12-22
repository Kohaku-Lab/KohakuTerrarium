/** What a phone says about a drive and offers to do with it. Pure functions over drive records. */

import { statusDisplay } from "@/utils/driveStatus"

const KNOWN = new Set([
  "draft",
  "active",
  "waiting",
  "blocked",
  "paused",
  "completed",
  "failed",
  "cancelled",
  "retired",
])

const ENDED = new Set(["completed", "failed", "cancelled", "retired"])

/** The string key of a status, or "" for one the app has no word for. */
export const statusKey = (status) => (KNOWN.has(status) ? `touch.drive.${status}` : "")

/** Icon and tone of a status. */
export const statusLook = (status) => statusDisplay(status)

/** The name of the creature a drive is given to; its id when that creature is gone, "" for none. */
export function assigneeName(record, creatures = []) {
  const id = record.assignee_creature_id
  return id ? creatures.find((c) => c.creature_id === id)?.name || id : ""
}

/** What needs the user's eye beside the status: string keys. */
export function driveTroubles(record, flags = {}) {
  const found = []
  if (record.assignment_state === "orphaned") found.push("touch.drive.orphaned")
  if (record.availability && record.availability !== "available")
    found.push("touch.drive.unavailable")
  if (flags?.deadLetter) found.push("touch.drive.undelivered")
  else if (flags?.retrying) found.push("touch.drive.retrying")
  return found
}

/**
 * The steps the user may take now, `{ id, icon, danger }` in display order:
 * go on with it, judge a proposed end, pass it on, end it.
 */
export function driveSteps(record, proposal) {
  const allowed = record.allowed_actions || []
  const may = (action) => allowed.includes(action)
  const { status } = record
  const move = may("transition")
  const ended = ENDED.has(status)
  const steps = [
    [may("verify_terminal") && proposal, "approve", "i-carbon-checkmark"],
    [may("verify_terminal") && proposal, "reject", "i-carbon-undo"],
    [move && status === "waiting", "wake", "i-carbon-alarm"],
    [move && ["draft", "paused", "blocked"].includes(status), "resume", "i-carbon-play"],
    [move && ["active", "waiting", "blocked"].includes(status), "pause", "i-carbon-pause"],
    [may("propose_terminal") && !proposal && status === "active", "finish", "i-carbon-checkmark"],
    [!ended && (may("assign") || may("reassign")), "assign", "i-carbon-user-follow"],
    [!ended && record.assignee_creature_id && may("unassign"), "unassign", "i-carbon-unlink"],
    [!ended && may("transfer_owner"), "owner", "i-carbon-user-role"],
    [move && ["active", "waiting", "paused"].includes(status), "block", "i-carbon-warning-alt"],
    [move && !ended, "cancel", "i-carbon-close", true],
  ]
  return steps
    .filter(([shown]) => shown)
    .map(([, id, icon, danger = false]) => ({ id, icon, danger }))
}
