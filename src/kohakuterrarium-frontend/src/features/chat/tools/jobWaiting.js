/** What a running job (an entry of the chat store's `runningJobs`) waits for, as text; "" when it runs. */
export function waitingText(job, t) {
  const { id, name, about, window } = job?.waitingFor || {}
  if (id === "user")
    return t(window ? "chat.call.waitingUserWindow" : "chat.call.waitingUser", { name: window })
  const other = [name, about].filter(Boolean).join(" · ")
  return other && t("chat.call.waitingFor", { name: other })
}
