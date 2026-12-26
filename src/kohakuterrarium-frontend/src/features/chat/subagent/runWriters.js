const FORK_INSTRUCTIONS = "[Private context fork instructions]"

function text({ content }) {
  return typeof content === "string"
    ? content
    : (content || []).map((part) => part?.text || "").join("\n")
}

/**
 * Who wrote a message with the role "user" in the run of a sub-agent: "creature", "user",
 * "kt", or "" when nobody knows. In sessions where that is not noted only the task has a
 * writer, by its place: behind the messages of the creature and the instructions of a fork.
 * `meta` is what the server says of the run.
 */
export function runWriters(messages, meta) {
  const isUser = (message) => message?.role === "user"
  if (messages.some((message) => isUser(message) && message.by))
    return (message) => message.by || ""
  const own = messages.slice(meta?.inherited_message_count || 0).filter(isUser)
  const task = own[own.findIndex((message) => text(message).startsWith(FORK_INSTRUCTIONS)) + 1]
  return (message) =>
    task && message === task ? (meta?.audience === "user" ? "user" : "creature") : ""
}
