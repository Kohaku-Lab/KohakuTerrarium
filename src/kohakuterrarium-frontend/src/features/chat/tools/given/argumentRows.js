/** What a call was given, one row for each argument. */

import { argsInOrder, argsOf } from "@/features/chat/tools/toolArgs"
import { toolOf } from "@/features/chat/tools/toolDraft"

import { withoutTyped } from "./typed"

// Read as sentences; every other argument is code, a name or a number.
const WORDS = new Set(["message", "task", "prompt", "question", "objective", "summary"])
// A list or an object up to this length stays on one line.
const SHORT_JSON = 80
// The lists of steps, which a model may also write as text.
const LISTS = new Set(["steps", "actions"])
// A call inside a sub-agent comes as one line, which stands here instead of its arguments.
const LINE = "info"

function jsonOf(value) {
  const line = JSON.stringify(value)
  return line.length > SHORT_JSON ? JSON.stringify(value, null, 2) : line
}

function listOf(value) {
  if (typeof value !== "string" || !/^\s*[[{]/.test(value)) return value
  try {
    return JSON.parse(value)
  } catch {
    return value
  }
}

function textOf(name, given) {
  const value = LISTS.has(name) ? listOf(given) : given
  return typeof value === "string" ? value : jsonOf(value)
}

/**
 * `[{name, text, words, hides}]` of a call: `words` for text that is read as sentences,
 * `hides` for one in which dots stand for what the creature typed, unless `typed`.
 */
export function argumentRows(call, { typed = false } = {}) {
  const tool = toolOf(call.name)
  const args = argsOf(call)
  if (!args) {
    const given = String(call.args || "")
    const shown = withoutTyped(tool, given)
    return given ? [{ name: "", text: typed ? given : shown, hides: shown !== given }] : []
  }
  const hidden = withoutTyped(tool, args)
  return argsInOrder(tool, args)
    .filter(([, value]) => value !== undefined)
    .map(([name, given]) => {
      const text = textOf(name, given)
      const shown = textOf(name, hidden[name])
      return {
        name: name === LINE ? "" : name,
        text: typed ? text : shown,
        words: WORDS.has(name),
        hides: shown !== text,
      }
    })
}
