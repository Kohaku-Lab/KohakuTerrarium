/**
 * A question a creature put to the user with the tool `ask`: a legacy UI event whose
 * payload has a `question_id`. One question can have several versions, `q_1a2b3c-1`,
 * `q_1a2b3c-2`: a message each. Pure functions.
 */

import { isOpenQuestion } from "@/features/chat/widgets/widgetModel"
import { fileKind } from "@/features/session/model/files/fileKind"
import { baseName } from "@/features/session/model/workspace/languageOf"

/** Whether `message` was put with `ask`. */
export const isAsked = (message) => !!message?.payload?.question_id

/** Whether the question `spec` hands in something for a yes, which only the user gives. */
export const isProposal = (spec) =>
  !!(spec?.yes || spec?.then?.length || spec?.show?.length) && !spec.options?.length

/** Whether a yes to `spec` can take one thing of it and leave another. */
export const hasParts = (spec) =>
  !!spec?.takes_yes && (spec.show || []).reduce((sum, one) => sum + (one.files || 1), 0) > 1

/** Whether its creature goes on and does not stand still for the answer. */
export const goesOn = (message) => isAsked(message) && message.payload.wait === false

/** Whether the creature of `item`, something that waits, goes on without its answer. */
export const isPatient = (item) =>
  item.message ? goesOn(item.message) : item.asked?.wait === false

/** The question a typed text answers: the one, and only thing, that a creature stands still for. */
export function answeredByTyping(messages) {
  const waiting = (messages || []).filter((m) => isOpenQuestion(m) && !goesOn(m))
  const prompts = waiting.filter((m) => m.uiEventType !== "card")
  return prompts.length === 1 && isAsked(prompts[0]) ? prompts[0] : null
}

/** All versions of one question in `messages`, the first one first. */
export function versionsOf(messages, questionId) {
  return (messages || [])
    .filter((message) => message.payload?.question_id === questionId)
    .sort((a, b) => (a.payload.number || 0) - (b.payload.number || 0))
}

const PATCH = /\.(?:diff|patch)$/i

/** What a shown thing is: pearl, link, or for a file diff, image, markdown, html, pdf, text, … */
export function shownKind(item) {
  if (item.kind !== "file") return item.kind
  return PATCH.test(item.name) ? "diff" : fileKind(item.name)
}

const ICONS = {
  pearl: "i-carbon-paint-brush",
  link: "i-carbon-link",
  diff: "i-carbon-compare",
  image: "i-carbon-image",
}
export const shownIcon = (item) => ICONS[shownKind(item)] || "i-carbon-document"

export const shownName = (item) => item.title || item.name || item.url || ""

/** What a thing is called in a list or a tab: the option it belongs to, or its file. */
export const shownLabel = (item) => item.pick || (item.path ? baseName(item.name) : shownName(item))

/**
 * Every thing to look at: those of the question, then those of its options, each once by
 * key. `pick` names the option, with the file where an option has several.
 */
export function allShown(spec) {
  const of = (items, option) =>
    (items || []).map((item, i) => ({
      ...item,
      key: option ? `${option.id}.${i}` : `${i}`,
      option: option ? String(option.id) : "",
      pick: option && [option.label, ...(items.length > 1 ? [shownLabel(item)] : [])].join(" · "),
    }))
  return [...of(spec.show), ...(spec.options || []).flatMap((option) => of(option.show, option))]
}

/** The same thing in the version before `message`, when its content is another one. */
export function formerOf(item, message, versions) {
  const before = versions.filter((one) => one.payload.number < message.payload.number).pop()
  const same = before && allShown(before.payload).find((one) => one.name === item.name)
  return item.kind === "file" && same?.url && item.url && same.sha256 !== item.sha256 ? same : null
}

const oneLine = (text) =>
  String(text || "")
    .replace(/\s+/g, " ")
    .trim()

/** What was answered, or how it ended, in words; "" while it is open. */
export function endOf(spec, resolution, t) {
  const { repliedActionId: action, repliedValues: values, repliedBy, ended } = resolution || {}
  if (ended === "replaced") return t("question.replaced")
  if (ended === "settled") return oneLine(values?.text) || t("question.settled")
  if (!action) {
    if (resolution.cancelled) return t("interaction.cancelled")
    if (resolution.timedOut) return t("interaction.timedOut")
    return resolution.superseded ? t("interaction.answeredElsewhere") : ""
  }
  const picked = [values?.selected ?? []].flat().map(String)
  const labels = (spec.options || []).filter((one) => picked.includes(String(one.id)))
  const word = { yes: t("question.saidYes"), no: t("question.saidNo") }[action]
  const parts = [word, ...labels.map((one) => one.label), oneLine(values?.text)]
  if (values?.remarks?.length) parts.push(t("question.remarks", { n: values.remarks.length }))
  return [parts.filter(Boolean).join(" · "), repliedBy].filter(Boolean).join(" · ")
}

const ANSWER = /^\[answer to q_[0-9a-f]{6} "([^\n]*?)"(?: from ([^\n\]]*))?\] /

// What the creature is told of its calls stands behind the yes, up to the end of the line.
const PRESSED =
  /^(?:(yes)(?:(?:\. (?:The calls|Now run the commands) you listed|, with what is said below\. )[^\n]*)?|(no), or not now|picked "([^\n]*)")(?=\n|$)/

/** `said`, as a list of sessions quotes the user, with a pressed yes or no in the words of `t`. */
export function quotedAnswer(said, t) {
  const [pressed, yes, no] = PRESSED.exec(said) || [""]
  const word = (yes && t("question.saidYes")) || (no && t("question.saidNo"))
  return word ? [word, said.slice(pressed.length).trim()].filter(Boolean).join(" · ") : said
}

/** `{title, by, text}` of a message that brings an answer, or null for any other text. */
export function answerIn(text, t) {
  const found = ANSWER.exec(typeof text === "string" ? text : "")
  if (!found) return null
  const said = text.slice(found[0].length)
  const [pressed, yes, no, picked] = PRESSED.exec(said) || [""]
  const word = (yes && t("question.saidYes")) || (no && t("question.saidNo")) || picked
  const rest = said.slice(pressed.length).trim()
  const isList = rest.startsWith("- ") && (word || rest.includes("\n- "))
  // Remarks are a list of their own, one alone is a sentence.
  const words = isList
    ? `${word || ""}\n${rest}`
    : [word, rest.replace(/^- /, "")].filter(Boolean).join(" · ")
  return { title: found[1], by: found[2] || "", text: words }
}
