/** The steps of a turn of a Gem in words: each a kind and what it was about. */

import { nameOf } from "@/features/gems/model/diary"
import { toolName } from "@/features/chat/tools/chatToolGrouping"
import { argsOf } from "@/features/chat/tools/toolArgs"

// So many kinds of steps are named, and so many subjects of each; the others are counted.
const NAMED = 2
const LONGEST = 80

const short = (value) => {
  const [line] = String(value ?? "")
    .trim()
    .split("\n")
  return line.length > LONGEST ? `${line.slice(0, LONGEST - 1)}…` : line
}
const siteOf = (url) => (URL.canParse(url) ? new URL(url).host : short(url))
const fileOf = (args) => nameOf(String(args.path ?? args.file_path ?? ""))

/** `[what it did, what it does while it runs]` of a call, each `[key, what]`. */
const KINDS = {
  kt_work: (args) => {
    if (!args.what && !args.state && !args.note)
      return args.wake ? ["wake", "list"] : ["list", "list"]
    if (["done", "dropped"].includes(args.state))
      return [args.state === "done" ? "did.finished" : "did.dropped", "list", args.what]
    return ["listed", "list", args.what]
  },
  kt_book: (args) => {
    if (args.out) return ["tookOut", "other"]
    return args.text ? ["noted", "write", args.text] : ["knows", "other"]
  },
  kt_look: (args) => (args.search ? ["searched", "other", args.search] : ["looked", "other"]),
  kt_start: (args) => ["given", "given", args.title],
  kt_send: (args) => ["sent", "writes", args.text],
  kt_change: () => ["set", "other"],
  kt_set: () => ["set", "other"],
  kt_point: () => ["showed", "other"],
  web_search: (args) => ["web", "web", args.query],
  web_fetch: (args) => ["page", "page", siteOf(args.url)],
  browser_navigate: (args) =>
    args.url ? ["page", "page", siteOf(args.url)] : ["browser", "browser"],
  read: (args) => ["read", "read", fileOf(args)],
  write: (args) => ["wrote", "write", fileOf(args)],
  edit: (args) => ["changed", "write", fileOf(args)],
  multi_edit: (args) => ["changed", "write", fileOf(args)],
  glob: () => ["files", "files"],
  grep: () => ["files", "files"],
  tree: () => ["files", "files"],
  bash: () => ["command", "command"],
  python: () => ["command", "command"],
  canvas: (args) => ["made", "write", args.title || fileOf(args)],
  info: () => ["learned", "other"],
  skill: () => ["learned", "other"],
  search_history: () => ["past", "other"],
  memory: (args) =>
    (args.action || "read") === "read" ? ["recalled", "other"] : ["remembered", "other", args.name],
  scratchpad: (args) =>
    args.action === "set" ? ["remembered", "other", args.key] : ["recalled", "other"],
  notebook_read: (args) => ["read", "read", fileOf(args)],
  notebook_edit: (args) => ["changed", "write", fileOf(args)],
  group_add_node: (args) => ["invited", "given", args.name],
  group_send: (args) => ["sent", "writes", args.message],
  send_channel: (args) => ["sent", "writes", args.message],
  send_message: (args) => ["sent", "writes", args.message],
  image_gen: () => ["picture", "other"],
  video_gen: () => ["video", "other"],
  adjust_view: () => ["view", "other"],
  wake_later: () => ["wake", "list"],
  delete_trigger: () => ["wake", "list"],
}

// The families of the other tools, by how their names begin.
const FAMILIES = [
  ["browser_", ["browser", "browser"]],
  ["computer_", ["computer", "computer"]],
  ["group_drive", ["goal", "other"]],
  ["drive_", ["goal", "other"]],
  ["group_", ["team", "other"]],
  ["mcp_", ["service", "other"]],
]

function kindOf(call) {
  if (call.kind === "subagent") return ["helper", "helper"]
  const name = toolName(call.name)
  if (Object.hasOwn(KINDS, name)) return KINDS[name](argsOf(call) || {})
  const family = FAMILIES.find(([begins]) => name.startsWith(begins))
  return family ? family[1] : ["other", "other", name]
}

// What its row, a card or the text already shows, or what is nobody's concern.
const SHOWN = new Set(["ask", "stop_task"])

export const isStep = (call) => !SHOWN.has(toolName(call.name))

const wordsOf = (part) => String(part.content ?? part.text ?? "").trim()

/** Whether a message is an answer with words in it. */
export const hasWords = (message) =>
  message.role === "assistant" &&
  (message.parts?.some((part) => part?.type === "text" && wordsOf(part)) ||
    (typeof message.content === "string" && !!message.content.trim()))

/** What a turn said before its first call; "" when it called nothing. */
export function firstWords(messages) {
  const parts = messages.flatMap((message) => (message.role === "assistant" && message.parts) || [])
  const first = parts.findIndex((part) => part?.type === "tool")
  return parts
    .slice(0, Math.max(0, first))
    .filter((part) => part?.type === "text")
    .map(wordsOf)
    .filter(Boolean)
    .join("\n\n")
}

/** All of the last text of `messages`, of which `said` is the beginning; "" when it is another one. */
export function lastWords(messages, said) {
  const parts = messages.flatMap((message) => (message.role === "assistant" && message.parts) || [])
  const texts = parts.filter((part) => part?.type === "text").map((part) => wordsOf(part))
  const last = texts.findLast(Boolean) || ""
  return last.startsWith(said) ? last : ""
}

function said(group, kind, what, t) {
  const words = short(what)
  const key = kind.includes(".") ? `gems.${kind}` : `gems.${group}.${kind}`
  const text = t(key, { what: words })
  // Without its subject the sentence ends before it.
  return words ? text : text.replace(/\s*[:：]?\s*$/u, "")
}

/** What `calls` did, in one line, those of one kind together; "" for none that is worth words. */
export function stepsText(calls, t) {
  const kinds = new Map()
  for (const call of calls.filter(isStep)) {
    const [kind, , what] = kindOf(call)
    const subjects = kinds.get(kind) || new Set()
    kinds.set(kind, subjects.add(short(what)))
  }
  if (!kinds.size) return ""
  const and = t("gems.diary.and")
  let more = 0
  const texts = [...kinds].map(([kind, subjects], at) => {
    const named = at < NAMED ? [...subjects].filter(Boolean).slice(0, NAMED) : []
    more += at < NAMED ? subjects.size - Math.max(1, named.length) : subjects.size
    return said("step", kind, named.join(and), t)
  })
  const text = texts.slice(0, NAMED).join(and)
  return more > 0 ? t("gems.step.more", { text, n: more }) : text
}

/** What the turn at the end of `messages` does now. */
export function doingText(messages, t) {
  const last = messages.findLast((message) => message.role === "assistant")
  const isLast = last && last === messages.findLast((message) => message.role !== "pearl")
  const part = isLast ? last.parts?.findLast((one) => one?.type) : null
  if (part?.type === "text" && String(part.content ?? part.text ?? "").trim())
    return t("gems.now.writes")
  if (part?.type !== "tool" || part.status !== "running") return t("gems.now.thinks")
  const [, now, what] = kindOf(part)
  return said("now", now, what, t)
}
