/** What a phone says about a drive and offers to do with it. Pure functions over drive records. */

import { canMove, standingOf, statusDisplay } from "@/features/drives/store/driveStatus"

const ENDED = new Set(["completed", "failed", "cancelled", "retired"])

/** Icon and tone of how a drive stands. */
export const statusLook = (record) => statusDisplay(standingOf(record))

/** What `names` (by id) calls the creature a drive is given to; its id when nobody knows, "" for none. */
export function assigneeName(record, names) {
  const id = record.assignee_creature_id
  return id ? names.get(id) || id : ""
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
 * go on with it, judge a proposed end, pass it on, end it. With `decided` the page
 * already asks whether it goes on or is done.
 */
export function driveSteps(record, proposal, decided = false) {
  const allowed = record.allowed_actions || []
  const may = (action) => allowed.includes(action)
  const { status } = record
  const move = (target) => may("transition") && canMove(status, target)
  const ended = ENDED.has(status)
  const steps = [
    [may("verify_terminal") && proposal, "approve", "i-carbon-checkmark"],
    [may("verify_terminal") && proposal, "reject", "i-carbon-undo"],
    [move("active") && status === "waiting", "wake", "i-carbon-alarm"],
    [
      move("active") && !["waiting", "cancelled"].includes(status) && !decided,
      "resume",
      "i-carbon-play",
    ],
    [move("active") && status === "cancelled", "restart", "i-carbon-restart"],
    [move("paused"), "pause", "i-carbon-pause"],
    [
      may("propose_terminal") && !proposal && status === "active" && !decided,
      "finish",
      "i-carbon-checkmark",
    ],
    [!ended && (may("assign") || may("reassign")), "assign", "i-carbon-user-follow"],
    [!ended && record.assignee_creature_id && may("unassign"), "unassign", "i-carbon-unlink"],
    [!ended && may("transfer_owner"), "owner", "i-carbon-user-role"],
    [move("blocked"), "block", "i-carbon-warning-alt"],
    [move("cancelled"), "cancel", "i-carbon-close", true],
  ]
  return steps
    .filter(([shown]) => shown)
    .map(([, id, icon, danger = false]) => ({ id, icon, danger }))
}
