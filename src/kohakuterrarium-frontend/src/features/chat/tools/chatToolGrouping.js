/**
 * Group assistant-message parts into render-friendly chunks.
 *
 * Plain tool calls and thoughts that stand next to one another are a run, which is one folded
 * line however many they are. A blank text in it is left out. Sub-agents and every other part
 * break the run. A run has the id of its first call, so it stays the same while streaming
 * appends to it and the renderer can preserve expansion state.
 */
import { plainEnd } from "./callEnd.js"

/** From how many calls on a run is folded, for pages of others that ask. */
export const DEFAULT_TOOL_BATCH_THRESHOLD = 1

/**
 * `{type: "part", part}` or `{type: "tool-batch", id, tools, parts}`: the calls of a run, and
 * those with the thoughts among them. One call alone is a part, and so are thoughts without a
 * call, several of them as one with `parts`. `writing`: the message is still being written.
 */
export function computeRenderGroups(parts, { writing = false } = {}) {
  const groups = []
  if (!parts || parts.length === 0) return groups

  let run = []
  const growing = growingOf(parts, writing)
  function flushRun() {
    const own = run.filter((part) => !isBlank(part))
    const tools = own.filter(isPlainCall)
    if (tools.length && own.length > 1)
      groups.push({ type: "tool-batch", tools, parts: own, id: batchId(tools[0]) })
    else if (own.length)
      groups.push({ type: "part", part: own.length > 1 ? thoughtsAsOne(own) : own[0] })
    run = []
  }

  for (const part of parts) {
    // Streaming may insert a null placeholder before a complete part arrives.
    // Dropping it is required because renderers dereference group.part.type.
    if (!part || typeof part !== "object" || !part.type) continue
    if (isPlainCall(part) || isThought(part) || (part !== growing && isBlank(part))) {
      run.push(part)
    } else {
      flushRun()
      groups.push({ type: "part", part })
    }
  }
  flushRun()
  return groups
}

const batchId = ({ id }) => (id == null ? undefined : `batch_${id}`)
const thoughtsAsOne = (parts) => ({ type: "reasoning", id: parts[0].id, parts })

/** The last text of a message that is still being written: reading it would redraw the whole message for every word. */
export const growingOf = (parts, writing) =>
  writing && parts.at(-1)?.type === "text" ? parts.at(-1) : null

export const isPlainCall = (part) => part?.type === "tool" && part.kind === "tool"

export const isThought = (part) => part?.type === "reasoning"

export const isBlank = (part) =>
  part.type === "text" && !String(part.content ?? part.text ?? "").trim()

/** The tool of a call without the id a running one carries: `bash` for `bash[ff6427]`. */
export const toolName = (name) => String(name || "").replace(/\[[0-9a-f]{6}\]$/i, "")

/**
 * Whether the batch `key` is open, by what the user opened in its message: until they press
 * its head it is as soon as one of its parts, `keys`, is, or a smaller batch that began with one.
 */
export const isBatchOpen = (opened, key, keys) =>
  opened[key] ?? keys.some((one) => opened[one] || opened[`batch_${one}`])

/**
 * What a batch `{ id, tools, parts, keys, live }` is drawn with, by what the user `opened` in its
 * message; `keys` are those of its parts. The head of a run with a single call is the line of that
 * call, so a press on it opens the call too. `opens`: several calls are listed until the user closes them.
 */
export function batchProps(opened, { id, tools, parts, keys, live }, opens = false) {
  const only = tools.length === 1 ? keys[parts.indexOf(tools[0])] : null
  const isListed = opens && only === null && opened[id] === undefined
  const isOpen = isListed || isBatchOpen(opened, id, keys)
  return {
    ...{ tools, parts, keys, live },
    expanded: isOpen,
    toolExpanded: opened,
    onToggle: () => {
      const next = only === null ? !isOpen : !(isOpen && opened[only])
      opened[id] = next
      if (only !== null) opened[only] = next
    },
    onToolToggle: (key, open) => {
      opened[id] = true
      opened[key] = open
    },
  }
}

/** Aggregate status and name counts for a tool-batch header. */
export function summarizeBatch(tools) {
  const counts = { done: 0, running: 0, error: 0, interrupted: 0, other: 0 }
  const names = new Map()
  for (const tool of tools) {
    const status = tool.notStarted || plainEnd(tool.result) ? "interrupted" : tool.status || "done"
    if (counts[status] !== undefined) counts[status] += 1
    else counts.other += 1
    const name = toolName(tool.name) || "tool"
    names.set(name, (names.get(name) || 0) + 1)
  }
  const nameList = Array.from(names.entries()).sort((a, b) => b[1] - a[1])
  return { counts, names: nameList, total: tools.length }
}
