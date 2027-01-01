/** The arguments of a screen call without what it types, which may be a login. */

export const DOTS = "••••••"

const TOOLS = new Set(["computer_do", "browser_act"])
// Each of the two takes the words of the other too: the list of steps, and what a step does.
const LISTS = new Set(["steps", "actions"])
const KINDS = ["do", "kind", "action"]
const TYPING = new Set(["type", "dialog"])
// The text of a step in the one line that tells of a call inside a sub-agent; it may be cut.
const IN_LINE = /(["']text["']\s*:\s*)(["'])(?:\\.|(?!\2)[^\\])*\\?(\2|$)/g

const isObject = (value) => Boolean(value) && typeof value === "object"

function hiddenStep(step) {
  if (!isObject(step)) return step
  const kinds = KINDS.map((word) => step[word]).filter(Boolean)
  const shown = hiddenIn(step)
  if (step.text && (!kinds.length || kinds.some((kind) => TYPING.has(String(kind).toLowerCase()))))
    shown.text = DOTS
  return shown
}

function hiddenSteps(given) {
  let steps = given
  if (typeof given === "string") {
    try {
      steps = JSON.parse(given)
    } catch {
      return given.trim() ? DOTS : given
    }
  }
  return Array.isArray(steps) ? steps.map(hiddenStep) : hiddenStep(steps)
}

const hiddenIn = (args) =>
  Object.fromEntries(
    Object.entries(args).map(([name, value]) => [
      name,
      LISTS.has(name) ? hiddenSteps(value) : value,
    ]),
  )

/** `args` of a call of `tool` with dots for the text that goes into the screen; steps that cannot be read are dots as a whole. */
export function withoutTyped(tool, args) {
  if (!TOOLS.has(tool)) return args
  if (!isObject(args)) return args ? DOTS : args
  const shown = hiddenIn(args)
  if (typeof args.info === "string") shown.info = args.info.replace(IN_LINE, `$1$2${DOTS}$3`)
  return shown
}
