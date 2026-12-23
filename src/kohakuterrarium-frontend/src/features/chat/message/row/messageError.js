/** What the box of a failed or stopped turn says, in the language of `t`. */

/** The headline: "Stopped", "Error", or the name of the error the server gave. */
export function errorTitle(t, message) {
  if (message.stopped) return t("chat.row.stopped")
  const type = message.errorType
  return !type || type === "Error" ? t("chat.row.error") : type
}

/** Why a turn was stopped, or "" when only the server's own sentence says it. */
export function stopReason(t, message) {
  const parts = message.stopParts
  if (!parts?.code) return ""
  const key = `chat.stopped.${parts.code}`
  const text = t(key, parts)
  return text === key ? "" : text
}
