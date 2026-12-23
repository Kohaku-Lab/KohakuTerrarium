/**
 * An answer is what a creature writes between two turns' starts: one row or
 * several, such as tool calls and then text. Pure functions over the rows of
 * a conversation.
 */

const STARTS = new Set(["user", "trigger"])

export const startsTurn = (row) => STARTS.has(row?.role) && !row.injectedMidTurn

const isAnswer = (row) =>
  (row?.role === "assistant" || row?.role === "error") && (row.parts?.length > 0 || row.isResponse)
const sameTurn = (a, b) => a.turnIndex == null || b.turnIndex == null || a.turnIndex === b.turnIndex

/** Whether no later row belongs to the answer of the row at `index`. */
export function endsAnswer(rows, index) {
  for (let i = index + 1; i < rows.length && !startsTurn(rows[i]); i++)
    if (isAnswer(rows[i])) return !sameTurn(rows[index], rows[i])
  return true
}

/** What one row says, without its tool calls and pictures. */
export function rowText(row) {
  if (!row.parts) return row.content || ""
  return row.parts
    .filter((part) => part.type === "text" && part.content)
    .map((part) => part.content)
    .join("")
}

/** What the whole answer says that ends at `index`. */
export function answerText(rows, index) {
  const texts = []
  for (let i = index; i >= 0 && !startsTurn(rows[i]); i--)
    if (isAnswer(rows[i])) {
      if (!sameTurn(rows[index], rows[i])) break
      texts.unshift(rowText(rows[i]))
    }
  return texts.filter(Boolean).join("\n\n")
}
