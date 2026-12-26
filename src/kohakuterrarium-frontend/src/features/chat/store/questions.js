/**
 * Questions of the tool `ask` among the messages of a conversation. One stays open after
 * its creature went on, comes again when its answer was taken back, and may stand in a
 * turn that is not loaded: then it is kept beside the messages.
 */

import { isOpenQuestion } from "@/state/message/widgetModel"
import { isAsked } from "@/features/questions/model"

const NOT_ENDED = {
  replied: false,
  superseded: false,
  timedOut: false,
  cancelled: false,
  answerCounted: false,
  ended: "",
  repliedActionId: "",
  repliedValues: null,
  repliedBy: "",
}

/** What of a question grows on its card: the listed calls that were made, and what managers said. */
const GROWING = ["done", "said"]

/** Take in what changed of `message`: nobody waits any more, a listed call was made, a manager spoke. */
export function patchQuestion(message, patch) {
  if (!isAsked(message)) return
  if (patch.left_open) message.payload = { ...message.payload, wait: false }
  for (const key of GROWING)
    if (Array.isArray(patch.state?.[key]))
      message.payload = { ...message.payload, [key]: patch.state[key] }
}

/** Keep on `fresh`, a question read from the history, what came to the `shown` one while it was read. */
export function keepGrown(shown, fresh) {
  if (!isAsked(fresh)) return
  for (const key of GROWING) {
    const [had, read] = [shown.payload?.[key] || [], fresh.payload[key] || []]
    if (had.length > read.length) fresh.payload = { ...fresh.payload, [key]: had }
  }
}

/** Open `message` again when it is a question that had ended and is now asked with `payload`. */
export function askAgain(message, payload) {
  if (!isAsked(message) || isOpenQuestion(message)) return
  Object.assign(message, NOT_ENDED, { payload: { ...message.payload, ...payload } })
}

/**
 * Bring `messages` in step with what the server says is open (`questions`, `{id, type,
 * payload}` each). Returns those that have no message here, made with `make(question)`.
 */
export function openBeside(messages, questions, make) {
  const known = new Map(messages.filter(isAsked).map((message) => [message.eventId, message]))
  for (const { id, payload } of questions) {
    const message = known.get(id)
    if (message) message.payload = { ...message.payload, wait: payload.wait !== false }
  }
  return questions.filter(({ id }) => !known.has(id)).map(make)
}

/** The messages of the conversation `tab` with the questions of turns that are not loaded first. */
export function withQuestionsBeside(chat, tab) {
  const messages = chat?.messagesByTab?.[tab] || []
  const beside = chat?.questionsBesideByTab?.[tab]
  if (!beside?.length) return messages
  const shown = new Set(messages.map((message) => message.eventId))
  return [...beside.filter((message) => !shown.has(message.eventId)), ...messages]
}
