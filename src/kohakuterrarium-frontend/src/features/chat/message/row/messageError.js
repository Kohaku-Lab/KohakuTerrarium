/** What the box of a failed or stopped turn says, in the language of `t`. */

import { momentLabel } from "@/features/cluster/away/useMachineTexts"
import { ON_THE_WAY, inSettings, knowsRefusal, refusalReason, refusalTitle } from "./refusal.js"
import { saidOfService } from "./refusedTool.js"

/** Injected by a conversation: `{last, goOn()}`, the id of the ended turn that can go on beyond its limit, and what has it go on. */
export const AFTER_LIMIT = Symbol("after-limit")

// How the server begins these errors (llm/deferred_provider.py).
const NO_USABLE_MODEL = "This creature has no usable model yet"
// How the plugin budget begins the refusal of a call (builtins/plugins/budget).
const BUDGET =
  /^Budget exhausted: the limit of (\S+)(?: (model calls|seconds|tool calls))? is reached/
const NO_MODEL_CHOSEN = "No LLM model configured and no default model set"

/** Why a turn found no model ("" when none was ever chosen); null for any other error. */
export function noModelReason(content) {
  if (typeof content !== "string" || !content.startsWith(NO_USABLE_MODEL)) return null
  const reason = content
    .slice(NO_USABLE_MODEL.length)
    .split(". Once ")[0]
    .replace(/^[:\s]+/, "")
  return reason.startsWith(NO_MODEL_CHOSEN) ? "" : reason
}

// How the server names it (llm/profiles/backend_registry.py).
const MISSING_PACKAGE = / needs the package '([^']+)', which is not installed on this machine/

/** The package that the machine of a creature lacks for its model, "" when that is not why. */
export const missingPackage = (reason) => reason?.match(MISSING_PACKAGE)?.[1] || ""

/** What to do without a model, for somebody who may connect one or not. */
export function noModelText(t, mayConnect) {
  return t(mayConnect ? "chat.noModel.text" : "chat.noModel.ask")
}

/** The headline: "Stopped", "Error", or the name of the error the server gave. */
export function errorTitle(t, message) {
  if (message.stopped) return t("chat.row.stopped")
  if (noModelReason(message.content) !== null) return t("chat.noModel.title")
  if (knowsRefusal(message.refusal)) return refusalTitle(t, message.refusal)
  if (message.errorType === NOT_COMPACTED) return t("chat.row.notCompacted")
  const type = message.errorType
  return !type || type === "Error" ? t("chat.row.error") : type
}

// The type of the error of a compaction.
const NOT_COMPACTED = "CompactError"

const HELP_OF = { region: "model", refused: "content", away: "busy" }
// Going on as it is would only be refused again.
const CHANGES = ["content", "picture", "size", "refused"]

/** That the message is kept, or has to be sent again; "" where that is of no use. */
export function refusalKept(t, { kind, again }) {
  if (CHANGES.includes(kind)) return ""
  return t(again ? "chat.refused.again" : "chat.refused.kept")
}

/** What helps after a refusal, when the service answers again, and that the message is kept where `goesOn`; a refusal with a command ends with what that command is for. */
export function refusalText(t, message, locale, { mayChange = true, goesOn = false } = {}) {
  const { kind, own, command, provider } = message.refusal
  const help = command ? "outside" : kind === "away" && own ? "own" : HELP_OF[kind] || kind
  const onTheWay = ON_THE_WAY.includes(kind)
  const others = !mayChange && (command || onTheWay || inSettings(message.refusal))
  const helps = onTheWay ? `chat.refusedTool.${kind}` : `chat.refused.help.${help}`
  return [
    message.returnsAt && t("outage.returns", { time: returnTime(message, locale) }),
    t(others ? "chat.refused.askHost" : helps, {
      command: `kt login ${provider}`,
    }),
    goesOn && (others || !command) && refusalKept(t, message.refusal),
  ]
    .filter(Boolean)
    .reduce((said, more) => said + (/[。？！]$/.test(said) ? "" : " ") + more)
}

const returnTime = (message, locale) => momentLabel(Date.parse(message.returnsAt), locale)

/** The text of the box, `content` unless there is a better one; when the service answers again stands first, as only that line shows. */
export function errorText(t, message, content, locale) {
  if (noModelReason(content) === null && knowsRefusal(message.refusal)) {
    const { note, command } = message.refusal
    const lines = [refusalText(t, message, locale), command, note]
    return [...lines, refusalReason(t, message.refusal)].filter(Boolean).join("\n")
  }
  const text =
    stopReason(t, message) ||
    (message.errorType === NOT_COMPACTED && saidOfService(t, content)) ||
    content
  if (!message.returnsAt) return text.trim()
  return `${t("outage.returns", { time: returnTime(message, locale) })}\n${text}`.trim()
}

/** What refused the calls, in the language of `t` when it was a budget. */
function whyRefused(t, why) {
  const [, count, unit = "money"] = why?.match(BUDGET) || []
  return count ? t(`chat.stopped.budget.${unit.replace(" ", "_")}`, { count }) : why
}

/** Why a turn was stopped, its cause first, or "" when only the server's own sentence says it. */
export function stopReason(t, message) {
  const reason = noModelReason(message.content)
  if (reason !== null) return [noModelText(t, true), reason].filter(Boolean).join("\n")
  const parts = message.stopParts
  if (!parts?.code) return ""
  const key = `chat.stopped.${parts.code}`
  const text = t(key, parts)
  return text === key ? "" : [whyRefused(t, parts.why), text].filter(Boolean).join("\n")
}
