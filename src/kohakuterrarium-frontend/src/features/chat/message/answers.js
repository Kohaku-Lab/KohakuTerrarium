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

const speaks = (row) => row?.role === "assistant" && isAnswer(row)

/** Whether the creature begins to answer with the row at `index`; an error is not its word. */
export function beginsAnswer(rows, index) {
  if (!speaks(rows[index])) return false
  for (let i = index - 1; i >= 0 && !startsTurn(rows[i]); i--)
    if (speaks(rows[i])) return !sameTurn(rows[index], rows[i])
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

/** The rows of the answer that ends at `index`, in their order. */
export function answerRows(rows, index = rows.length - 1) {
  const found = []
  for (let i = index; i >= 0 && !startsTurn(rows[i]); i--)
    if (isAnswer(rows[i])) {
      if (!sameTurn(rows[index], rows[i])) break
      found.unshift(rows[i])
    }
  return found
}

/** What the whole answer says that ends at `index`. */
export const answerText = (rows, index) =>
  answerRows(rows, index).map(rowText).filter(Boolean).join("\n\n")
