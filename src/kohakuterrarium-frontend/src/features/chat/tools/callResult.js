/** What a finished call shows as its result. */

export function extractTextContent(content) {
  if (typeof content === "string") return content
  if (!Array.isArray(content)) return ""
  return content
    .filter((part) => part?.type === "text")
    .map((part) => part.text || "")
    .join("\n")
}

/** What a finished call shows: its output, led by its error when the output does not say it. */
export function resultWithError(output, data) {
  const error = data.error ? String(data.error) : ""
  if (!output?.length) return error
  const interrupted = data.interrupted || data.final_state === "interrupted"
  if (!error || interrupted || extractTextContent(output).includes(error)) return output
  const line = `Error: ${error}`
  return Array.isArray(output) ? [{ type: "text", text: line }, ...output] : `${line}\n${output}`
}
