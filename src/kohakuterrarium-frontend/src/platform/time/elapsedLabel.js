/** Elapsed seconds since `startedAt` as a short label ("" when unknown). */
export function elapsedLabel(startedAt, now = Date.now()) {
  if (!startedAt) return ""
  const secs = Math.max(0, Math.floor((now - startedAt) / 1000))
  if (secs < 60) return `${secs}s`
  const mins = Math.floor(secs / 60)
  if (mins < 60) return `${mins}m ${secs % 60}s`
  return `${Math.floor(mins / 60)}h ${mins % 60}m`
}
