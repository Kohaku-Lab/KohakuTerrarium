/** What a call was given, one row for each argument. */

import { argsInOrder, argsOf } from "@/features/chat/tools/toolArgs"
import { toolOf } from "@/features/chat/tools/toolDraft"

// Read as sentences; every other argument is code, a name or a number.
const WORDS = new Set(["message", "task", "prompt", "question", "objective", "summary"])
// A list or an object up to this length stays on one line.
const SHORT_JSON = 80
// Tools that take a list of steps: that argument, and the field in which a step says what it does.
const STEPS = { computer_do: ["steps", "do"], browser_act: ["actions", "kind"] }
// Steps whose text goes into a field of the screen, which may be a login.
const TYPES = new Set(["type", "dialog"])
// A call inside a sub-agent comes as one line, which stands here instead of its arguments.
const LINE = "info"
const DOTS = "••••••"

function jsonOf(value) {
  const line = JSON.stringify(value)
  return line.length > SHORT_JSON ? JSON.stringify(value, null, 2) : line
}

function listOf(value) {
  if (typeof value !== "string" || !value.trimStart().startsWith("[")) return value
  try {
    return JSON.parse(value)
  } catch {
    return value
  }
}

/** `steps` with dots for what was typed, or null when nothing was. A list that cannot be read may hold some. */
function withDots(steps, does) {
  if (typeof steps === "string") return steps.trim() ? DOTS : null
  let typed = false
  const hide = (step) => {
    if (!step || typeof step !== "object") return step
    const shown = { ...step }
    if (TYPES.has(step[does]) && step.text) {
      shown.text = DOTS
      typed = true
    }
    if (Array.isArray(step.steps)) shown.steps = step.steps.map(hide)
    return shown
  }
  const hidden = Array.isArray(steps) ? steps.map(hide) : null
  return typed ? hidden : null
}

/**
 * `[{name, text, words, hides}]` of a call: `words` for text that is read as sentences,
 * `hides` for one in which dots stand for what the creature typed, unless `typed`.
 */
export function argumentRows(call, { typed = false } = {}) {
  const args = argsOf(call)
  if (!args) return call.args ? [{ name: "", text: String(call.args) }] : []
  const tool = toolOf(call.name)
  const [listed, does] = STEPS[tool] || []
  return argsInOrder(tool, args)
    .filter(([, value]) => value !== undefined)
    .map(([name, given]) => {
      const value = name === listed ? listOf(given) : given
      const hidden = name === listed ? withDots(value, does) : null
      const shown = hidden && !typed ? hidden : value
      const text = typeof shown === "string" ? shown : jsonOf(shown)
      return { name: name === LINE ? "" : name, text, words: WORDS.has(name), hides: !!hidden }
    })
}
