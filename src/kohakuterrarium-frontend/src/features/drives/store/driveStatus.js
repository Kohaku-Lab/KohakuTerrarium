/**
 * Presentation helpers for Drive records — one place so every surface marks a
 * state identically (design §12.1: status color alone is insufficient; every
 * state has a text + icon label, and recovery/blocked/failure never read as
 * ordinary success). The words come from `useDriveText`.
 */

/** status value -> {icon, tone}. tone drives text/border color classes. */
const STATUS_DISPLAY = {
  draft: { icon: "i-carbon-document", tone: "neutral" },
  active: { icon: "i-carbon-play-filled-alt", tone: "good" },
  waiting: { icon: "i-carbon-time", tone: "info" },
  blocked: { icon: "i-carbon-warning-alt", tone: "bad" },
  paused: { icon: "i-carbon-pause-filled", tone: "warn" },
  completed: { icon: "i-carbon-checkmark-filled", tone: "done" },
  failed: { icon: "i-carbon-close-filled", tone: "bad" },
  cancelled: { icon: "i-carbon-subtract-alt", tone: "neutral" },
  retired: { icon: "i-carbon-archive", tone: "neutral" },
  // An active one that has no turn now: see `standingOf`.
  stopped: { icon: "i-carbon-stop-outline", tone: "warn" },
  resting: { icon: "i-carbon-time", tone: "info" },
  // The sign of what is at work: its creatures and jobs are.
  waits: { icon: "i-carbon-circle-dash animate-spin", tone: "good" },
}

const COUNT_AS_ACTIVE = ["resting", "waits"]
/** What a list of drives can be narrowed to; one that rests or waits for its team counts as active. */
export const DRIVE_STATUSES = Object.keys(STATUS_DISPLAY).filter(
  (status) => !COUNT_AS_ACTIVE.includes(status),
)

/** How `record` stands: its status, or "stopped", "waits" or "resting" for an active one without a turn now. */
export function standingOf(record) {
  if (record?.status !== "active") return record?.status
  if (record.stopped) return "stopped"
  if (record.waits_for?.length) return "waits"
  return Date.parse(record.goes_on_at || "") > Date.now() ? "resting" : "active"
}

/** The statuses a drive can be moved to by hand from each status. */
const MOVES = {
  draft: ["active", "cancelled"],
  active: ["paused", "blocked", "cancelled"],
  waiting: ["active", "paused", "blocked", "cancelled"],
  blocked: ["active", "paused", "cancelled"],
  paused: ["active", "blocked", "cancelled"],
  cancelled: ["active"],
}

export const canMove = (status, target) => (MOVES[status] || []).includes(target)

const AVAILABILITY_DISPLAY = {
  available: null,
  registration_disabled: { tone: "bad" },
  registration_unavailable: { tone: "bad" },
  registration_incompatible: { tone: "bad" },
}

/** Tailwind/unocss classes per tone, for text + chip backgrounds. */
export const TONE_TEXT = {
  good: "text-aquamarine",
  done: "text-sage-ink",
  info: "text-sapphire dark:text-sapphire-light",
  warn: "text-amber-shadow dark:text-amber-light",
  bad: "text-coral",
  neutral: "text-warm-500",
}

export const TONE_CHIP = {
  good: "bg-aquamarine/15 text-aquamarine-shadow dark:text-aquamarine-light",
  done: "bg-sage/15 text-sage-ink",
  info: "bg-sapphire/15 text-sapphire dark:text-sapphire-light",
  warn: "bg-amber/15 text-amber-shadow dark:text-amber-light",
  bad: "bg-coral/15 text-coral-shadow dark:text-coral-light",
  neutral: "bg-warm-200/60 dark:bg-warm-700/60 text-warm-500",
}

export const TONE_BORDER = {
  good: "border-l-aquamarine",
  done: "border-l-sage",
  info: "border-l-sapphire",
  warn: "border-l-amber",
  bad: "border-l-coral",
  neutral: "border-l-warm-300 dark:border-l-warm-700",
}

export function statusDisplay(status) {
  return STATUS_DISPLAY[status] || { icon: "i-carbon-help", tone: "neutral" }
}

export function availabilityDisplay(availability) {
  return AVAILABILITY_DISPLAY[availability] || null
}

/** Whether a record is in a state that must be surfaced prominently. */
export function isAttention(record, flags = {}) {
  if (!record) return false
  if (["blocked", "failed"].includes(record.status)) return true
  if (record.assignment_state === "orphaned") return true
  if (record.availability && record.availability !== "available") return true
  if (flags.deadLetter) return true
  return false
}

/** "user:alice" -> {kind, identity}. Tolerates missing/odd input. */
export function parseActor(actor) {
  if (!actor || typeof actor !== "string") return { kind: "", identity: actor || "" }
  const idx = actor.indexOf(":")
  if (idx < 0) return { kind: "", identity: actor }
  return { kind: actor.slice(0, idx), identity: actor.slice(idx + 1) }
}
