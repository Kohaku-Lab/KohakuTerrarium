/** The guides through the ways most people connect a model; `features/pointing` shows them. */

import { point } from "@/features/pointing/pointing"

const RESULT = ["setup.problem", "setup.done"]
const STARTED = ["setup.models", ...RESULT]

const step = (control, text, done, unless = [], values = {}) => ({
  control,
  text,
  done,
  unless,
  values,
})

/** From an attempt that runs to a model that answered. */
const result = (done = "done", values) => [
  step("setup.models", "models", "click", RESULT),
  step("setup.problem", "problem", "next", ["setup.models", "setup.done"]),
  step("setup.models", "models", "click", ["setup.done"]),
  step("setup.done", done, "next", [], values),
]

const checked = [step("setup.send", "send", "click", STARTED), ...result()]

const PROGRAMS = {
  claude: ["claude-code", "Claude Code"],
  agy: ["agy", "Google Antigravity"],
}

function program(id, name) {
  const values = { program: name }
  return [
    step(`setup.way:program:${id}`, "program.way", "click", [], values),
    step("setup.install", "program.install", "click", ["setup.command", ...STARTED], values),
    step("setup.command", "program.command", "click", STARTED),
    step("setup.search", "program.look", "click", STARTED),
    ...result("done.program", values),
  ]
}

/** This device cannot have the program: its way leads to the KT of a computer. */
const elsewhere = (id, name) => [
  step(`setup.way:program:${id}`, "program.way", "click", [], { program: name }),
  step("setup.elsewhere", "program.elsewhere", "click", [], { program: name }),
]

/** On a phone KT installs the program itself, and the program asks for the login. */
const kept = (id, name) => {
  const values = { program: name }
  return [
    step(`setup.way:program:${id}`, "program.way", "click", [], values),
    step(
      "setup.keep",
      "program.keep",
      "click",
      ["setup.keep.sign-in", "setup.installed", ...STARTED],
      values,
    ),
    step(
      "setup.keep.sign-in",
      "program.keepSignIn",
      "click",
      ["setup.installed", ...STARTED],
      values,
    ),
    ...result("done.program", values),
  ]
}

const LESSONS = {
  codex: [
    step("setup.way:codex", "codex.way", "click"),
    step("setup.sign-in", "codex.page", "click", STARTED),
    ...result(),
  ],
  claude: program(...PROGRAMS.claude),
  agy: program(...PROGRAMS.agy),
  openrouter: [
    step("setup.way:key:openrouter", "openrouter.way", "click"),
    step("setup.key-page:openrouter", "openrouter.page", "click", STARTED),
    step("setup.value:key", "openrouter.key", "filled", STARTED),
    ...checked,
  ],
  own: [
    step("setup.way:address", "own.way", "click"),
    step("setup.value:address", "own.address", "filled", STARTED),
    step("setup.api", "own.api", "next", STARTED),
    step("setup.value:key", "own.key", "filled", STARTED),
    ...checked,
  ],
}

/** What somebody may have, in the order it is offered. */
export const LESSON_IDS = Object.keys(LESSONS)

/** Those whose way is among `sources`, as setup lists them. */
export function lessonsOf(sources) {
  const ways = sources.flatMap(({ id, pages = [] }) => [id, ...pages.map((one) => `key:${one.id}`)])
  return LESSON_IDS.filter((id) => ways.includes(LESSONS[id][0].control.replace("setup.way:", "")))
}

/** Lead the user through lesson `id`, in the words of `t`; `sources` are the ways on the page. */
export function showLesson(id, t, sources = []) {
  const [provider] = PROGRAMS[id] || []
  const source = provider && sources.find((one) => one.provider === provider)
  const steps = source?.elsewhere ? elsewhere : source?.kept ? kept : null
  const send = t("setup.value.send")
  const said = ({ text, values, ...rest }) => ({
    ...rest,
    text: t(`connect.${text}`, { send, ...values }),
  })
  return point((steps ? steps(...PROGRAMS[id]) : LESSONS[id]).map(said))
}
