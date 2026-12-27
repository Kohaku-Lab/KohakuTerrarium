import { isOpenQuestion } from "@/state/message/widgetModel"

/** Whether what `job` waits for is itself held by a question that the user has not answered. */
export function waitsForAnswer(chat, job) {
  const { id } = job?.waitingFor || {}
  const rows = [
    ...(chat.messagesByTab?.[job?.tab] || []),
    ...(chat.questionsBesideByTab?.[job?.tab] || []),
  ]
  return !!id && rows.some((row) => row.payload?.job_id === id && isOpenQuestion(row))
}

/**
 * What a running job (an entry of the chat store's `runningJobs`) waits for, as text; "" when it
 * runs. `asked` is what `waitsForAnswer` says of it.
 */
export function waitingText(job, t, asked = false) {
  const { id, name, about, window } = job?.waitingFor || {}
  if (id === "user")
    return t(window ? "chat.call.waitingUserWindow" : "chat.call.waitingUser", { name: window })
  if (id?.startsWith("machine:")) return t("machine.silent", { machine: name })
  // A job is called `tool[id]`; the id is only needed where nothing says what it does.
  const other = [about ? name?.replace(/\[\w+\]$/, "") : name, about].filter(Boolean).join(" · ")
  return other && t(asked ? "chat.call.waitingAnswer" : "chat.call.waitingFor", { name: other })
}
