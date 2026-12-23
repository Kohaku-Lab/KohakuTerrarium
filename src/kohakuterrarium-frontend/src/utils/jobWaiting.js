/** What a running job (an entry of the chat store's `runningJobs`) waits for, as text; "" when it runs. */
export function waitingText(job, t) {
  const { name, about } = job?.waitingFor || {}
  const other = [name, about].filter(Boolean).join(" · ")
  return other && t("chat.call.waitingFor", { name: other })
}
