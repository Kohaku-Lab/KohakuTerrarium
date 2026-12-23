/** The name the session is saved under: what the session APIs take, and the id shown to the user. */
export function savedSessionName(ctx) {
  const instance = ctx.instance.value
  return ctx.chat.sessionInfo?.sessionId || instance?.session_id || ctx.sessionId.value || ""
}
