/** The one-line argument summary of a tool call, with the file it names set apart. */

import { parseLocalPath } from "@/features/chat/markdown/localPaths.js"
import { toolOf } from "@/features/chat/tools/toolDraft"

const PATH_KEYS = new Set(["path", "file_path", "filename", "notebook_path"])
// Tools whose path is always a file, whatever its name looks like.
const FILE_TOOLS = new Set([
  "read",
  "write",
  "edit",
  "multi_edit",
  "notebook_read",
  "notebook_edit",
])
// The row cuts the line where it ends; this only keeps a whole file out of it.
const MAX_VALUE = 200
// Tools whose result has its own card in the chat; only these arguments say anything beside it.
const CARD_TOOL_ARGS = {
  canvas: ["title", "path"],
  // Former names of `canvas`, in sessions recorded before.
  show_app: ["title"],
  canvas_image: ["path"],
}

// Tools that take a list of steps, with the field in which each says what it does.
const STEP_TOOLS = { computer_do: "do", browser_act: "kind" }

/** The arguments with the one that says what the call is about in front. */
function leadFirst(call, args) {
  const leads = (key) => key === "command" || (FILE_TOOLS.has(call.name) && PATH_KEYS.has(key))
  const entries = Object.entries(args)
  return [...entries.filter(([key]) => leads(key)), ...entries.filter(([key]) => !leads(key))]
}

/** The list that `value` is, also as JSON text; a value that is none stays as it is. */
function listOf(value) {
  if (typeof value !== "string" || !value.trimStart().startsWith("[")) return value
  try {
    return JSON.parse(value)
  } catch {
    return value
  }
}

/** A value in words: steps as what their field `does` says, other lists and objects as JSON. */
function textOf(given, does) {
  const value = does ? listOf(given) : given
  if (!value || typeof value !== "object") return value
  const steps = does && Array.isArray(value) && value.length && value.every((step) => step?.[does])
  return steps ? value.map((step) => step[does]).join(", ") : JSON.stringify(value)
}

export function argsOf(call) {
  if (typeof call.args !== "string") return call.args || {}
  try {
    const parsed = JSON.parse(call.args)
    return parsed && typeof parsed === "object" ? parsed : null
  } catch {
    return null
  }
}

function fileTarget(call, args, value) {
  let target = parseLocalPath(value, "link")
  if (!target && FILE_TOOLS.has(call.name) && !/[\\/]$|^[a-z][a-z\d+.-]+:|^[\\/]{2}/i.test(value))
    target = { path: value, line: null, endLine: null }
  if (!target) return null
  // `read` counts lines from zero.
  const offset = Number(args.offset)
  if (call.name === "read" && offset > 0 && !/\.pdf$/i.test(target.path)) {
    const limit = Number(args.limit)
    return { ...target, line: offset + 1, endLine: limit > 1 ? offset + limit : null }
  }
  return target
}

/**
 * `[{text, file}]`: pieces to show in order; `file` is `{path, line, endLine}` on the
 * path's piece. `carded`: a call that ended well has a card with its title.
 */
export function toolArgPieces(shown, { carded = false } = {}) {
  // a call that runs has its number behind its name
  const call = { ...shown, name: toolOf(shown.name) }
  if (!call.args) return []
  const args = argsOf(call)
  let shownKeys = CARD_TOOL_ARGS[call.name]
  if (shownKeys && carded && call.status === "done")
    shownKeys = shownKeys.filter((key) => key !== "title")
  if (!args) return shownKeys ? [] : [{ text: String(call.args).slice(0, 80), file: null }]
  if (
    !shownKeys &&
    typeof call.args === "string" &&
    !STEP_TOOLS[call.name] &&
    !Object.keys(args).some((key) => PATH_KEYS.has(key))
  )
    return [{ text: call.args.slice(0, MAX_VALUE), file: null }]
  return leadFirst(call, args)
    .filter(([key, value]) => (shownKeys ? shownKeys.includes(key) : key !== "info" || value))
    .flatMap(([key, raw]) => {
      const value = textOf(raw, STEP_TOOLS[call.name])
      const long = typeof value === "string" && value.length > MAX_VALUE
      const shown = long ? `${value.slice(0, MAX_VALUE)}...` : value
      const file =
        PATH_KEYS.has(key) && typeof value === "string" ? fileTarget(call, args, value) : null
      if (!file) return [{ text: `${key}=${shown} `, file: null }]
      return [
        { text: `${key}=`, file: null },
        { text: String(shown), file },
        { text: " ", file: null },
      ]
    })
}
