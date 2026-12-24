/** What the box of a failed or stopped turn says, in the language of `t`. */

import { momentLabel } from "@/features/cluster/away/useMachineTexts"
import { inSettings, knowsRefusal, refusalReason, refusalTitle } from "./refusal.js"
import { saidOfService } from "./refusedTool.js"

// How the server begins these errors (llm/deferred_provider.py).
const NO_USABLE_MODEL = "This creature has no usable model yet"
// How the plugin budget begins the refusal of a call (builtins/plugins/budget).
const BUDGET = /^Budget exhausted: the limit of (\S+) (model calls|seconds|tool calls) is reached/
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

/** What helps after a refusal, when the service answers again, and that the message is kept where `goesOn`. */
export function refusalText(t, message, locale, { mayChange = true, goesOn = false } = {}) {
  const { kind, own } = message.refusal
  const settings = inSettings(message.refusal)
  const help = kind === "away" && own ? "own" : HELP_OF[kind] || kind
  return [
    message.returnsAt && t("outage.returns", { time: returnTime(message, locale) }),
    settings && !mayChange ? t("chat.refused.askHost") : t(`chat.refused.help.${help}`),
    goesOn && !CHANGES.includes(kind) && t("chat.refused.kept"),
  ]
    .filter(Boolean)
    .reduce((said, more) => said + (/[。？！]$/.test(said) ? "" : " ") + more)
}

const returnTime = (message, locale) => momentLabel(Date.parse(message.returnsAt), locale)

/** The text of the box, `content` unless there is a better one; when the service answers again stands first, as only that line shows. */
export function errorText(t, message, content, locale) {
  if (noModelReason(content) === null && knowsRefusal(message.refusal)) {
    const help = refusalText(t, message, locale)
    return [help, refusalReason(t, message.refusal)].filter(Boolean).join("\n")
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
  const [, count, unit] = why?.match(BUDGET) || []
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
