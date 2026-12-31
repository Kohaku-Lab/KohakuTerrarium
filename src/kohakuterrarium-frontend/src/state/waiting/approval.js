/**
 * A tool approval as the phone shows it: who asks for what, the whole call as
 * text, and which of the offered answers mean allow once, always, never ask
 * again and deny.
 */

import { baseName } from "@/design/format/paths"
import { signsShown } from "@/design/format/signs"
import { generationText } from "@/state/waiting/generationText"
import { creaturesOf, cutOffKey, shownWho } from "@/state/waiting/shownWho"

export const LONG_LINES = 8
const LONG_CHARS = 600
// The part of a long call a card has room for.
const HEAD = { lines: 4, chars: 200 }
const TAIL = { lines: 2, chars: 130 }

/** One value alone is its own text; several are named, long ones on lines of their own. */
export function callText(args) {
  if (args.length === 1) return args[0].value
  return args
    .map(({ name, value }) =>
      value.includes("\n") ? `${name}:\n${value.replace(/^/gm, "  ")}` : `${name}: ${value}`,
    )
    .join("\n")
}

/** The words of the answer that ends all asking: for all of KT, or for the creatures of one account. */
const neverKey = (option) => (option?.reach === "mine" ? "touch.ask.neverMine" : OPTIONS.never_ask)

/** Whether `message` is an approval that was answered with "never ask again". */
export const endedAllAsking = (message) =>
  message?.uiEventType === "confirm" &&
  message.replied === true &&
  message.repliedActionId === "never_ask"

/**
 * The approval `message` asks for, or null when it is another kind of question:
 * `{ tool, covers, subagent, cwd, at, truncated, text, lines, long, allow, always, never, neverText, deny }`.
 * `covers` is what "always" holds for, `neverText` the key of what "never" says. A card shows only the `excerptOf` a `long` one.
 */
export function approvalOf(message) {
  const payload = message?.payload || {}
  if (message?.uiEventType !== "confirm" || !payload.tool || !Array.isArray(payload.args)) {
    return null
  }
  const option = (id) => (payload.options || []).find((o) => o?.id === id) || null
  const allow = option("allow_once")
  const deny = option("deny")
  if (!allow || !deny) return null
  const text = callText(payload.args)
  const lines = text.split("\n")
  return {
    tool: payload.tool,
    covers: payload.always || payload.tool,
    subagent: payload.subagent || "",
    cwd: payload.cwd || "",
    /** The place it runs at when only the creature's tools are there; `cwd` is a folder of there. */
    at: signsShown(payload.at),
    truncated: Boolean(payload.truncated),
    text,
    lines,
    long: Boolean(payload.truncated) || lines.length > LONG_LINES || text.length > LONG_CHARS,
    allow: allow.id,
    always: option("allow_session")?.id || null,
    never: option("never_ask")?.id || null,
    neverText: neverKey(option("never_ask")),
    deny: deny.id,
  }
}

const FAMILIES = {
  "browser_*": "touch.ask.allBrowser",
  "computer_*": "touch.ask.allComputer",
  change_files: "touch.ask.allFiles",
  group_add_node: "touch.ask.allAdding",
}

/** What an "always allow" holds for, in words: a family such as `browser_*`, changing files, adding creatures, or a tool by its name; and the place `at` which alone it holds. */
export const allowedName = (covers, t, at = "") => {
  const name = FAMILIES[covers] ? t(FAMILIES[covers]) : covers
  return at ? `${name} (${at})` : name
}

const BETWEEN_HAN = /(\p{Script=Han}) (?=\p{Script=Han})/gu

/** The answer that holds for more than one call, in words; `key` is its sentence. */
export const alwaysText = (key, covers, t, at = "") =>
  t(key, { tool: allowedName(covers, t, at) }).replace(BETWEEN_HAN, "$1")

const value = (args, name) => args?.find((arg) => arg.name === name)?.value || ""
// Where only the first words of a call are known, they are the path of a file tool.
const FILE_NAME = /\.\w+$/
const toFile = (id) => (args, text) => {
  const path = args ? value(args, "path") : FILE_NAME.test(text) ? text : ""
  return { id, what: baseName(path) }
}
const COMMAND = () => ({ id: "command", what: "" })
// What a call of a tool is for the user; any other tool is asked about by its name.
const DEEDS = {
  write: toFile("write"),
  edit: toFile("change"),
  multi_edit: toFile("change"),
  notebook_edit: toFile("change"),
  bash: COMMAND,
  python: COMMAND,
  group_add_node: (args) => ({ id: "addCreature", what: value(args, "name") }),
  group_channel: (args) => ({
    id: value(args, "action") === "create" ? "addChannel" : "",
    what: value(args, "channel"),
  }),
}

/** What a call does, in words such as "write recipes.html"; "" when only the tool can be named. */
export function deedOf({ tool, args = null, text = "" }, t) {
  const { id = "", what = "" } = DEEDS[tool]?.(args, text) || {}
  return id && (what || id === "command") ? t(`touch.ask.do.${id}`, { what }) : ""
}

/** The deed when it names all that is asked; of a command its beginning says more. */
export const wholeDeedOf = (ask, t) => (DEEDS[ask.tool] !== COMMAND && deedOf(ask, t)) || ""

const OPTIONS = {
  allow_once: "touch.ask.allow",
  allow_session: "touch.ask.always",
  deny: "touch.ask.deny",
  never_ask: "touch.ask.never",
}

/**
 * The question and the answers of a confirm prompt in the user's language,
 * `{ prompt, options }`. Of anything but a tool approval they are as they came.
 */
export function confirmWords(payload, t) {
  const { tool, always: covers, subagent, prompt = "", options = [] } = payload || {}
  const at = signsShown(payload?.at)
  if (!tool || !options.some(({ id }) => id === "allow_once")) return { prompt, options }
  const always = subagent ? "touch.ask.alwaysRun" : OPTIONS.allow_session
  const label = (option) => {
    const { id, label } = option
    if (id === "allow_session") return alwaysText(always, covers || tool, t, at)
    if (id === "never_ask") return t(neverKey(option))
    return OPTIONS[id] ? t(OPTIONS[id], { tool }) : label
  }
  const what = deedOf(payload, t)
  const question = `chat.widget.${what ? "allowThat" : "allowTool"}${subagent ? "Sub" : ""}`
  return {
    prompt: t(question, {
      tool: at ? `${tool} (${at})` : tool,
      what: at && what ? t("worksAt.doneAt", { what, place: at }) : what,
      name: subagent,
    }),
    options: options.map((option) => ({ ...option, label: label(option) })),
  }
}

/**
 * The first and the last lines of a long approval, `{ head, tail }`. The end of
 * a `truncated` call is not known here, so it has no tail.
 */
export function excerptOf({ text, lines, truncated }) {
  const many = lines.length > LONG_LINES
  const start = [...(many ? lines.slice(0, HEAD.lines).join("\n") : text)]
  const end = [...(many ? lines.slice(-TAIL.lines).join("\n") : text)]
  const head = start.slice(0, HEAD.chars).join("") + (start.length > HEAD.chars ? "…" : "")
  if (truncated) return { head, tail: "" }
  const cut = end.length > TAIL.chars
  return { head, tail: (cut ? "…" : "") + end.slice(-TAIL.chars).join("") }
}

const width = (text) => [...text].reduce((n, ch) => n + (ch > "\u2e7f" ? 2 : 1), 0)

/** `path`, or "…" and as many of its last folders as fit in `max` columns. */
export function pathEnd(path, max = 40) {
  if (width(path) <= max) return path
  const parts = path.split(/(?=[\\/])/)
  let end = parts.pop()
  while (parts.length && width(parts.at(-1) + end) < max) end = parts.pop() + end
  return `…${end}`
}

/** The first line of an argument; of a list of steps the whole first one. The server's list has the same. */
function startOf(value) {
  const lines = value.split("\n").filter((line) => line.trim())
  if (!lines[0]?.startsWith("- ")) return lines[0]?.trim() || ""
  const next = lines.findIndex((line, i) => i > 0 && !line.startsWith("  "))
  const first = next < 0 ? lines : lines.slice(0, next)
  return first.map((line, i) => (i ? line : line.slice(2)).trim()).join(", ")
}

/** The first words of a question, for a row. */
export function promptSummary(message) {
  const approval = approvalOf(message)
  if (approval) return message.payload.args.map(({ value }) => startOf(value)).find(Boolean) || ""
  const payload = message?.payload || {}
  return String(payload.prompt || payload.title || "").split("\n")[0]
}

/**
 * What `item` asks in short, `{ tool, args, subagent, text }` with no tool when it
 * is no approval; null when only who waits is known.
 */
export function askOf(item) {
  if (!item.message) return item.asked || null
  const { tool = "", subagent = "" } = approvalOf(item.message) || {}
  return { tool, args: item.message.payload?.args, subagent, text: promptSummary(item.message) }
}

/** Who asks `item`, with the generation of the creature that does in a comparison. */
export const speakerOf = (item, t) =>
  [shownWho(item), item.generation && generationText(item.generation, t)]
    .filter(Boolean)
    .join(" · ")

/**
 * One line for a place that already shows `name`: what is asked, after who
 * asks unless that is `name` too, or just that someone waits.
 */
export function waitLine(item, name, t) {
  const ask = askOf(item) || {}
  const { tool = "", text = "" } = ask
  if (item.cutOff) {
    const line = t(cutOffKey(item, "line"))
    const isNamed = shownWho(item) === name || creaturesOf(item).includes(name)
    return isNamed ? line : `${shownWho(item)} · ${line}`
  }
  const who = item.who === name ? name : speakerOf(item, t)
  if (item.drive) {
    const line = t("drive.stop.line", { status: t("drive.status.stopped"), why: text })
    return who === name ? line : `${who} · ${line}`
  }
  const what =
    wholeDeedOf(ask, t) || [tool && text ? `${tool}:` : tool, text].filter(Boolean).join(" ")
  if (what) return who === name ? what : `${who} · ${what}`
  if (who !== name) return t("touch.lab.waits", { who })
  const waits = t("touch.ask.waits")
  return waits[0].toUpperCase() + waits.slice(1)
}
