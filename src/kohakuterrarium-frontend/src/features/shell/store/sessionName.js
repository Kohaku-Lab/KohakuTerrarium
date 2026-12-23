/** Session names, as opposed to the ids the server gives. */

const GRAPH_ID = /^graph_[0-9a-f]{12}$/

/** Whether `text` names a session; an id, or the `target` itself, does not. */
export function isSessionName(text, target = "") {
  return typeof text === "string" && Boolean(text.trim()) && text !== target && !GRAPH_ID.test(text)
}

/** The first of `names` that is one, else "". */
export function firstSessionName(names, target = "") {
  return names.find((name) => isSessionName(name, target)) || ""
}
