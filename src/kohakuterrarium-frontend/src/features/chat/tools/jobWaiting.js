/** What a running job (an entry of the chat store's `runningJobs`) waits for, as text; "" when it runs. */
export function waitingText(job, t) {
  const { id, name, about, window } = job?.waitingFor || {}
  if (id === "user")
    return t(window ? "chat.call.waitingUserWindow" : "chat.call.waitingUser", { name: window })
  if (id?.startsWith("machine:")) return t("machine.silent", { machine: name })
  // A job is called `tool[id]`; the id is only needed where nothing says what it does.
  const other = [about ? name?.replace(/\[\w+\]$/, "") : name, about].filter(Boolean).join(" · ")
  return other && t("chat.call.waitingFor", { name: other })
}
