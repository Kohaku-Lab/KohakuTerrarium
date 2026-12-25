/** A conversation as rounds, so that two of them can stand side by side: pure functions over its rows. */

import { rowText, startsTurn } from "@/features/chat/message/answers"

const isQuestion = (row) => row?.role === "user" && startsTurn(row)

/**
 * `[{question, rows}]`: what the user said, and `{message, index}` for each row that
 * followed. What stands before the first question belongs to its round.
 */
export function roundsOf(messages) {
  const rounds = []
  for (const [index, message] of messages.entries()) {
    const last = rounds.at(-1)
    if (!isQuestion(message)) {
      if (last) last.rows.push({ message, index })
      else rounds.push({ question: null, rows: [{ message, index }] })
    } else if (last && !last.question) last.question = message
    else rounds.push({ question: message, rows: [] })
  }
  return rounds
}

const showsMedia = (part) =>
  part.resultMeta?.media?.pinned !== false &&
  (part.resultParts || []).some((one) => one?.type === "image_url" || one?.type === "file")

/** Whether `part` is how an answer came about, and not a part of it. */
const isStep = (part) => part?.type === "reasoning" || (part?.type === "tool" && !showsMedia(part))

/** The steps in `rows`: the tool calls, and whether it thought. */
export function stepsOf(rows) {
  const parts = rows.flatMap(({ message }) => message.parts || []).filter(isStep)
  return {
    tools: parts.filter((part) => part.type === "tool"),
    thought: parts.some((part) => part.type === "reasoning"),
  }
}

/** `rows` without the steps; a row that held nothing else is left out. */
export function withoutSteps(rows) {
  return rows.flatMap((row) => {
    const { message } = row
    if (message.role !== "assistant" || !message.parts?.some(isStep)) return [row]
    const left = { ...message, parts: message.parts.filter((part) => part && !isStep(part)) }
    const says = rowText(left).trim() || left.parts.some((part) => part.type !== "text")
    return says ? [{ ...row, message: left }] : []
  })
}
