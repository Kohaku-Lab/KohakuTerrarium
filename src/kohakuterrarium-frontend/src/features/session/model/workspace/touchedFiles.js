/**
 * Files the creatures touched in a session, derived from the tool parts of
 * the chat store's messages (sub-agent child tools included). One entry
 * per (file, action), the latest occurrence winning; newest first. Shell
 * commands are entries too: `command` (first line) set, `path` empty.
 */

import { wasRefused } from "@/features/chat/tools/callEnd"
import { fileKey, fullPath } from "@/features/session/model/files/paths"

const READ_TOOLS = new Set(["read"])
const WRITE_TOOLS = new Set(["write", "edit", "multi_edit"])
const EXEC_TOOLS = new Set(["bash"])
export const TOUCHED_ACTIONS = ["wrote", "read", "errored", "exec"]

function argsOf(part) {
  const args = part?.args
  if (typeof args === "string") {
    try {
      return JSON.parse(args)
    } catch {
      return {}
    }
  }
  return args || {}
}

/** The path a tool call names, or "". */
export function toolPath(part) {
  const args = argsOf(part)
  return args.file_path || args.path || args.filename || ""
}

/** `toolPath`, or the whole path of the file that a call changed: its creature may work in
 * another folder by now. */
export function changedPath(part) {
  return part.resultMeta?.change?.path || toolPath(part)
}

const BETWEEN = "\n⋯\n"

/** {old, new} of one replacement as KT or another harness names it, else null. */
function replacementOf(edit) {
  const before = edit?.old ?? edit?.old_string
  const after = edit?.new ?? edit?.new_string
  return typeof before === "string" && typeof after === "string"
    ? { old: before, new: after }
    : null
}

/** The {old, new} text of each hunk of a unified diff. */
function hunksOf(diff) {
  const hunks = []
  for (const line of diff.split("\n")) {
    const hunk = hunks[hunks.length - 1]
    if (line.startsWith("@@")) hunks.push({ old: [], new: [] })
    else if (hunk && line && !line.startsWith("\\")) {
      if (line[0] !== "+") hunk.old.push(line.slice(1))
      if (line[0] !== "-") hunk.new.push(line.slice(1))
    }
  }
  return hunks.map((hunk) => ({ old: hunk.old.join("\n"), new: hunk.new.join("\n") }))
}

/** {old, new}: what an edit call replaces, several places parted by a "⋯" line; null for a call without one. */
export function toolDiff(part) {
  const args = argsOf(part)
  let changes = [replacementOf(args)]
  if (Array.isArray(args.edits)) changes = args.edits.map(replacementOf)
  else if (args.diff && typeof args.diff === "string") changes = hunksOf(args.diff)
  changes = changes.filter(Boolean)
  if (!changes.length) return null
  return {
    old: changes.map((change) => change.old).join(BETWEEN),
    new: changes.map((change) => change.new).join(BETWEEN),
  }
}

/** The first line of a shell tool's command, or "". */
export function toolCommand(part) {
  const command = argsOf(part).command
  return typeof command === "string" ? command.trim().split("\n")[0].trim() : ""
}

function failed(part) {
  return part.status === "error" || !!part.error
}

/** {action, path, command} for a tool part, or null when it touches nothing. */
function touchOf(part) {
  if (part.notStarted || wasRefused(part.result)) return null
  if (EXEC_TOOLS.has(part.name)) {
    const command = toolCommand(part)
    return command ? { action: failed(part) ? "errored" : "exec", path: "", command } : null
  }
  const path = changedPath(part)
  let action = null
  if (READ_TOOLS.has(part.name)) action = "read"
  else if (WRITE_TOOLS.has(part.name)) action = "wrote"
  if (!path || !action) return null
  return { action: failed(part) ? "errored" : action, path, command: "" }
}

/**
 * Walk `messagesByTab` once. Returns {wrote, read, errored, exec}, each a
 * newest-first list of {path, node, command, action, tool, diff, order}.
 * `placeOf(tab)` gives the {pwd, node} that the paths of a conversation start from.
 */
export function collectTouched(messagesByTab, placeOf = () => ({ pwd: "", node: "" })) {
  const latest = new Map()
  let order = 0
  const visit = (part, { pwd, node }) => {
    if (part?.type !== "tool" && !part?.name) return
    const touch = touchOf(part)
    const path = touch?.path && fullPath(pwd, touch.path)
    if (touch)
      latest.set(`${touch.action}\u0000${path && fileKey(node, path)}\u0000${touch.command}`, {
        ...touch,
        path,
        node,
        tool: part.name,
        diff: path ? toolDiff(part) : null,
        order: order++,
      })
    for (const child of part.children || []) visit(child, { pwd, node })
  }
  for (const [tab, messages] of Object.entries(messagesByTab || {})) {
    const place = placeOf(tab)
    for (const msg of messages || [])
      for (const part of msg?.parts || []) if (part?.type === "tool") visit(part, place)
  }
  const groups = Object.fromEntries(TOUCHED_ACTIONS.map((a) => [a, []]))
  for (const entry of latest.values()) groups[entry.action].push(entry)
  for (const list of Object.values(groups)) list.sort((a, b) => b.order - a.order)
  return groups
}

/** Last three path segments, for compact display. */
export function shortPath(path) {
  return String(path || "")
    .replace(/\\/g, "/")
    .split("/")
    .slice(-3)
    .join("/")
}
