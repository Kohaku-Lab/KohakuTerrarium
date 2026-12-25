/** Why a drive stopped, in the language of `translate`; a row of what waits says it without the other words of drives. */

/** The word for `value` of an open set, or the value itself when `key` has none. */
export const wordOf = (translate, key, value) => {
  const text = translate(key)
  return text === key ? String(value || "—") : text
}

export function stopWords(translate) {
  /** Why a drive has no next turn; "" while it has one, or when only its status is known. */
  function why(stopped) {
    if (!stopped) return ""
    const { reason, used, limit, text, money } = stopped
    if (["blocked", "other"].includes(reason))
      return text && wordOf(translate, `drive.cause.${text}`, text)
    if (reason === "money") return translate(`drive.stop.money${money.name ? "Above" : ""}`, money)
    const size = reason === "time" ? 60 : 1
    return translate(`drive.stop.${reason}`, {
      used: Math.round(used / size),
      limit: Math.round(limit / size),
    })
  }

  /** `why` as a line that stands alone, where no status is shown. */
  function stoppedLine(stopped) {
    const said = why(stopped)
    if (stopped.reason === "proposed") return said
    const blocked = stopped.reason === "blocked"
    const status = translate(blocked ? "drive.status.blocked" : "drive.status.stopped")
    return said ? translate("drive.stop.line", { status, why: said }) : status
  }

  return { why, stoppedLine }
}
