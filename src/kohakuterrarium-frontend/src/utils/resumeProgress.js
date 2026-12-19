import { reactive } from "vue"

/** Progress of the resumes this page started, by saved session name. */
export const resumeProgress = reactive({})

export function setResumeProgress(sessionName, status) {
  resumeProgress[sessionName] = {
    phase: status?.phase || "starting",
    done: Number.isFinite(status?.done) ? status.done : null,
    total: Number.isFinite(status?.total) ? status.total : null,
  }
}

export function clearResumeProgress(sessionName) {
  delete resumeProgress[sessionName]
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
