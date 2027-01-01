/** The one-line argument summary of a tool call, with the file it names set apart. */

import { parseLocalPath } from "@/features/markdown/localPaths.js"
import { withoutTyped } from "@/features/chat/tools/given/typed"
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
// What these write is shown as a change below the line, which names only the file.
const CHANGE_TOOLS = new Set(["write", "edit", "multi_edit", "notebook_edit"])
// The row cuts the line where it ends; this only keeps a whole file out of it.
const MAX_VALUE = 200
// Tools whose result has its own card in the chat; only these arguments say anything beside it.
const CARD_TOOL_ARGS = {
  canvas: ["title", "path"],
  ask: ["title"],
  // Former names of `canvas`, in sessions recorded before.
  show_app: ["title"],
  canvas_image: ["path"],
}

// Tools that take a list of steps, with the field in which each says what it does.
const STEP_TOOLS = { computer_do: "do", browser_act: "kind" }

// What a call on the team says without the names of its arguments, in this order.
const TEAM_ARGS = {
  group_add_node: ["name", "task"],
  group_send: ["to", "message"],
  send_channel: ["channel", "message"],
  group_channel: ["action", "channel", "creature_id"],
  group_control_node: ["action", "creature_id"],
  group_remove_node: ["creature_id"],
  group_wire: ["action", "from", "to"],
}
// Of these the words stand after a dot.
const WORDS = new Set(["task", "message"])

// What a call is about: the first of these that it has, which stands without its name.
const LEADS = [
  ...["steps", "actions"],
  ...["command", "pattern", "query", "url", ...PATH_KEYS, "title", "name", "channel"],
  ...["prompt", "question", "message", "task", "code"],
]

/** The name of the argument that says what the call is about, or undefined. */
const leadOf = (args, keys, does) =>
  keys.find((key) => (typeof args[key] === "string" ? args[key].trim() : does && isList(args[key])))

/** The arguments with those that say what the call is about in front. */
function leadFirst(args, leads) {
  const first = leads.filter((key) => key in args).map((key) => [key, args[key]])
  return [...first, ...Object.entries(args).filter(([key]) => !leads.includes(key))]
}

const isList = (value) => Array.isArray(value) && value.length > 0

/** What a step names beside its kind; of what is typed nothing. */
function targetOf(step, kind) {
  if (kind === "run")
    return String(step.code ?? "")
      .trim()
      .split("\n")[0]
  if (kind === "open" || kind === "menu") return step.text
  if (kind === "click" && step.text) return `“${step.text}”`
  return kind === "key" || kind === "press" ? step.keys || step.key : ""
}

/** The steps in a few words; pauses are left out beside others. */
function stepsText(steps, does) {
  const acts = steps.filter((step) => step[does] !== "wait" || step.until)
  return (acts.length ? acts : steps)
    .map((step) => [step[does], targetOf(step, step[does])].filter(Boolean).join(" "))
    .join(", ")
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
  const steps = does && isList(value) && value.every((step) => step?.[does])
  return steps ? stepsText(value, does) : JSON.stringify(value)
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

/** What the tool `name` is about, by the names of its arguments. */
const leadsOf = (name, args, among = null) =>
  TEAM_ARGS[name] || [leadOf(args, among || LEADS, STEP_TOOLS[name])]

/** The arguments of a call, `[name, value]` each, with what it is about in front. */
export const argsInOrder = (name, args) => leadFirst(args, leadsOf(name, args))

function fileTarget(call, args, value) {
  let target = parseLocalPath(value, "link")
  if (!target && FILE_TOOLS.has(call.name) && !/[\\/]$|^[a-z][a-z\d+.-]+:|^[\\/]{2}/i.test(value))
    target = { path: value, line: null, endLine: null }
  if (!target) return null
  const offset = Number(args.offset)
  if (call.name === "read" && offset > 0 && !/\.pdf$/i.test(target.path)) {
    const limit = Number(args.limit)
    return { ...target, line: offset, endLine: limit > 1 ? offset + limit - 1 : null }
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
  const args = withoutTyped(toolOf(call.name), argsOf(call))
  const team = TEAM_ARGS[call.name]
  let shownKeys = CARD_TOOL_ARGS[call.name]
  if (shownKeys && carded && call.status === "done")
    shownKeys = shownKeys.filter((key) => key !== "title")
  if (!args)
    return shownKeys
      ? []
      : [{ text: String(withoutTyped(toolOf(call.name), call.args)).slice(0, 80), file: null }]
  if (
    !shownKeys &&
    !team &&
    typeof call.args === "string" &&
    !STEP_TOOLS[call.name] &&
    !Object.keys(args).some((key) => PATH_KEYS.has(key))
  )
    return [{ text: call.args.slice(0, MAX_VALUE), file: null }]
  if (CHANGE_TOOLS.has(call.name) && Object.keys(args).some((key) => PATH_KEYS.has(key)))
    shownKeys = [...PATH_KEYS]
  const leads = leadsOf(call.name, args, shownKeys)
  return leadFirst(args, leads)
    .filter(([key, value]) => (shownKeys ? shownKeys.includes(key) : key !== "info" || value))
    .flatMap(([key, raw], at) => {
      const value = textOf(raw, STEP_TOOLS[call.name])
      const long = typeof value === "string" && value.length > MAX_VALUE
      const shown = long ? `${value.slice(0, MAX_VALUE)}...` : value
      const file =
        PATH_KEYS.has(key) && typeof value === "string" ? fileTarget(call, args, value) : null
      const dot = team && at && WORDS.has(key) ? "· " : ""
      // The steps of a sub-agent have one line instead of arguments.
      const named = leads.includes(key) ? dot : key === "info" ? "" : `${key}=`
      if (!file) return [{ text: `${named}${shown} `, file: null }]
      return [
        ...(named ? [{ text: named, file: null }] : []),
        { text: String(shown), file },
        { text: " ", file: null },
      ]
    })
}
