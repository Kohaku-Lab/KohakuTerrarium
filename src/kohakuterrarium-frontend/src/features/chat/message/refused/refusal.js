/** What a refusal of a service is on the page, as `utils/refusal.py` tells it. */

import { hasText, loadAllTexts, messages, textsComplete } from "@/platform/i18n/locales"

const TITLE = "chat.refused.title."

/** Injected by a conversation: `{model(), compact()}`, the ways out that its creature has. */
export const AFTER_REFUSAL = Symbol("after-refusal")

/** Kinds where an address was not reached, whoever is there. */
export const ON_THE_WAY = ["unreached", "untrusted", "proxy", "proxy_sign_in", "not_allowed"]

const FIXED_IN_SETTINGS = ["key", "sign_in", "expired", "address"]

/** Whether this page has words for the refusal. */
export const knowsRefusal = (refusal) => hasText(`${TITLE}${refusal?.kind}`)

export const refusalTitle = (t, { kind, service, model }) =>
  t(`${TITLE}${kind}`, { service, model })

/** Whether only the settings of the provider help. */
export const inSettings = ({ kind, own, command }) =>
  !command && (FIXED_IN_SETTINGS.includes(kind) || (kind === "away" && !!own))

/** The buttons that lead out of it, the one that helps most first. */
export function refusalSteps(refusal) {
  if (inSettings(refusal)) return refusal.provider ? ["open", "model"] : ["model"]
  if (refusal.kind === "credit" && refusal.page) return ["pay", "model"]
  if (refusal.kind === "context") return ["compact", "model"]
  return ["model"]
}

const inPlain = (kind) =>
  new RegExp(
    `^${messages.en[TITLE + kind]
      .replace(/[.*+?^$()|[\]\\]/g, "\\$&")
      .replace("{service}", "(?<service>.+?)")
      .replace("{model}", "(?<model>.+?)")}\\.(?: (?:It said|The reason): (?<said>.*))?$`,
  )
const patterns = () =>
  Object.keys(messages.en)
    .filter((key) => key.startsWith(TITLE))
    .map((key) => key.slice(TITLE.length))
    .map((kind) => [kind, inPlain(kind)])
let plain = null

/** The refusal that the error of a sub-agent, a tool or an install begins with, and the lines after it; null for others. */
export function refusalInResult(result) {
  if (typeof result !== "string") return null
  const [first, ...rest] = result
    .trim()
    .replace(/^ERROR: /, "")
    .split("\n")
  // Results are in English; reading whether it is here looks again once it is.
  if (textsComplete()) plain ??= patterns()
  else loadAllTexts().catch(() => {})
  for (const [kind, pattern] of plain ?? patterns()) {
    const found = pattern.exec(first)
    if (found) return { refusal: { kind, ...found.groups }, rest: rest.join("\n").trim() }
  }
  return null
}

// Kinds that this computer noticed: the reason is not the words of the service.
const NOTICED_HERE = [...ON_THE_WAY, "program", "ended"]

/** The service's own words, or the reason that KT found; "" without one. */
export function refusalReason(t, { kind, service, said }) {
  if (!said) return ""
  if (NOTICED_HERE.includes(kind)) return t("chat.refusedTool.reason", { said })
  return service ? t("chat.refused.said", { service, said }) : said
}

/** The error of a sub-agent in the language of `t`, "" when it is no refusal. */
export function saidInResult(t, result) {
  const found = refusalInResult(result)
  if (!found) return ""
  const { refusal, rest } = found
  return [refusalTitle(t, refusal), refusalReason(t, refusal), rest].filter(Boolean).join("\n\n")
}

/** What was refused, for the middle of a sentence; another `error` as it is. */
export function refusedInShort(t, error) {
  const found = refusalInResult(error)
  return found ? refusalTitle(t, found.refusal) : error || ""
}
