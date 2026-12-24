/** What a Symbiont asks the user, as the messages that a chat has for a question. Pure functions. */

const OVER = ["answered", "closed"]

/** The message of an entry of the kind `question`; `end` is the entry that answered or closed it. */
export function messageOf(entry, end = null) {
  const message = {
    role: "ui_event",
    uiEventType: entry.type,
    eventId: entry.id,
    interactive: true,
    payload: entry.spec,
  }
  if (!end) return message
  if (end.kind === "answered")
    return { ...message, replied: true, repliedActionId: end.action, repliedValues: end.values }
  if (end.reason === "cancelled") return { ...message, cancelled: true }
  const repliedValues = end.text ? { text: end.text } : null
  return { ...message, superseded: true, ended: end.reason, repliedValues }
}

/**
 * The timeline with its questions: `{entries, messages}`. `entries` begin with those of `open`
 * that lie before what is loaded, and are without those that only close one; `messages` are the
 * questions by the id of their version.
 */
export function withQuestions(entries, open = []) {
  const ends = new Map(
    entries.filter((one) => OVER.includes(one.kind)).map((one) => [one.question, one]),
  )
  const loaded = new Set(entries.map((one) => one.seq))
  const before = open.filter((one) => !loaded.has(one.seq) && !ends.has(one.id))
  const all = [...before, ...entries.filter((one) => one.kind !== "closed")]
  const asked = all.filter((one) => one.kind === "question")
  return {
    entries: all.sort((a, b) => a.seq - b.seq),
    messages: Object.fromEntries(asked.map((one) => [one.id, messageOf(one, ends.get(one.id))])),
  }
}
