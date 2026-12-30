import { reactive } from "vue"

/** Progress of the resumes this page started, by saved session name. */
export const resumeProgress = reactive({})

const CONVERTING = ["reading", "copying", "migrating", "compacting"]
/** What comes before the first step of a conversion, or between two. */
const BEFORE = ["starting", "opening"]

export function setResumeProgress(sessionName, status) {
  const before = resumeProgress[sessionName]
  const phase = status?.phase || "starting"
  // An older machine tells only the phase.
  const converts =
    (status?.converts ?? CONVERTING.includes(phase)) ||
    Boolean(before?.converts && BEFORE.includes(phase))
  const seconds = converts ? status?.seconds || 0 : 0
  const begun = Date.now() - seconds * 1000
  const done = Number.isFinite(status?.done) ? status.done : null
  resumeProgress[sessionName] = {
    phase,
    /** It is being brought into the present format, and since when. */
    converts,
    since: converts ? Math.min(before?.since || begun, begun) : 0,
    label: before?.label || "",
    // A conversion never goes back.
    done: converts && before?.converts ? Math.max(done || 0, before.done || 0) : done,
    total: Number.isFinite(status?.total)
      ? status.total
      : converts
        ? (before?.total ?? null)
        : null,
  }
}

/** Say of a session called `label`, if that is known, that it is converted before it goes on. */
export function expectConversion(sessionName, label) {
  setResumeProgress(sessionName, { converts: true, done: 0, total: 100 })
  if (label) resumeProgress[sessionName].label = label
}

export function clearResumeProgress(sessionName) {
  delete resumeProgress[sessionName]
}

/** How far a counted step is, in percent; null for one that is not counted. */
export function percentOf({ done, total }) {
  if (!(total > 0) || done == null) return null
  return Math.min(100, Math.floor((done / total) * 100))
}

/** What a resuming row says: the phase with its share done, or the plain label. */
export function resumeLabel(t, sessionName) {
  const status = sessionName ? resumeProgress[sessionName] : null
  if (!status) return t("sessions.resuming")
  const key = `sessions.resumePhase.${status.converts ? "converting" : status.phase}`
  const phase = t(key)
  if (phase === key) return t("sessions.resuming")
  const percent = percentOf(status)
  return percent === null ? phase : `${phase} ${percent}%`
}
