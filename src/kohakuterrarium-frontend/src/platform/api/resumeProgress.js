import { reactive } from "vue"

/** Progress of the resumes this page started, by saved session name. */
export const resumeProgress = reactive({})

const CONVERTING = ["copying", "migrating", "compacting"]

export function setResumeProgress(sessionName, status) {
  const before = resumeProgress[sessionName]
  const phase = status?.phase || "starting"
  resumeProgress[sessionName] = {
    phase,
    /** It is brought into the present format, and has been read about more than once. */
    converts: Boolean(before?.converts) || CONVERTING.includes(phase),
    lasts: Boolean(before),
    done: Number.isFinite(status?.done) ? status.done : null,
    total: Number.isFinite(status?.total) ? status.total : null,
  }
}

export function clearResumeProgress(sessionName) {
  delete resumeProgress[sessionName]
}

/** A second line for a resume that takes long because it converts the session, else "". */
export function resumeNote(t, sessionName) {
  const status = sessionName ? resumeProgress[sessionName] : null
  return status?.converts && status.lasts ? t("sessions.resumeConverts") : ""
}

/** What a resuming row says: the phase with its share done, or the plain label. */
export function resumeLabel(t, sessionName) {
  const status = sessionName ? resumeProgress[sessionName] : null
  if (!status) return t("sessions.resuming")
  const key = `sessions.resumePhase.${status.phase}`
  const phase = t(key)
  if (phase === key) return t("sessions.resuming")
  if (status.total > 0 && status.done != null) {
    const percent = Math.min(100, Math.floor((status.done / status.total) * 100))
    return `${phase} ${percent}%`
  }
  return phase
}
