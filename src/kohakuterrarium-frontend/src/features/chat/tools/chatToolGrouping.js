/**
 * Group assistant-message parts into render-friendly chunks.
 *
 * Plain tool calls and thoughts that stand next to one another are a run; it becomes one
 * accordion from two calls and three rows on, and stays flat below. A blank text in it is left
 * out. Sub-agents and every other part break the run. Each batch ID comes from its first tool,
 * so it stays stable as streaming appends later tool calls and the renderer can preserve
 * expansion state.
 */
import { plainEnd } from "./callEnd.js"

export const DEFAULT_TOOL_BATCH_THRESHOLD = 3
const LEAST_CALLS = 2

/**
 * `{type: "part", part}` or `{type: "tool-batch", id, tools, parts}`: its calls, and those with
 * the thoughts among them. The thoughts after the last call stay out of the run while the
 * message ends in them and is still being written (`writing`), and above words that follow.
 */
export function computeRenderGroups(parts, { writing = false } = {}) {
  const groups = []
  if (!parts || parts.length === 0) return groups

  let run = []
  const growing = growingOf(parts, writing)
  function flushRun(next) {
    const calls = run.findLastIndex(isPlainCall) + 1
    const own = run.slice(0, calls).filter((part) => !isBlank(part))
    const after = run.slice(calls)
    const isOut = next ? next.type === "text" : writing
    if (!isOut) own.push(...after.filter(isThought))
    const tools = own.filter(isPlainCall)
    if (tools.length >= LEAST_CALLS && own.length >= DEFAULT_TOOL_BATCH_THRESHOLD)
      groups.push({ type: "tool-batch", tools, parts: own, id: `batch_${tools[0].id}` })
    else for (const part of own) groups.push({ type: "part", part })
    for (const part of after) if (isOut || !isThought(part)) groups.push({ type: "part", part })
    run = []
  }

  for (const part of parts) {
    // Streaming may insert a null placeholder before a complete part arrives.
    // Dropping it is required because renderers dereference group.part.type.
    if (!part || typeof part !== "object" || !part.type) continue
    if (isPlainCall(part) || isThought(part) || (part !== growing && isBlank(part))) {
      run.push(part)
    } else {
      flushRun(part)
      groups.push({ type: "part", part })
    }
  }
  flushRun()
  return groups
}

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
