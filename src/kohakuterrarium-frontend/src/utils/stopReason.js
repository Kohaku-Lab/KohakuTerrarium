const REFUSED = /^the same call was refused (\d+) times \((.+)\)$/

/** Why a turn was stopped, in the user's language; a reason of another plugin stays as it is. */
export function stopReason(text, t) {
  const [, n, tool] = REFUSED.exec(text) || []
  return n ? t("chat.stopped.refused", { n, tool }) : text
}
