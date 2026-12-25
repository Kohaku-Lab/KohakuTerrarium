/**
 * The widget object a renderer receives, built from a chat message.
 *
 * A ``role: "widget"`` message is a generic widget; a ``role: "ui_event"``
 * message is one of the legacy kinds and maps to ``kt.<kind>`` with its old
 * payload as the spec and its answered / superseded / timed-out / cancelled flags as
 * ``resolution``.
 */

export const LEGACY_KINDS = Object.freeze([
  "card",
  "ask_text",
  "confirm",
  "selection",
  "progress",
  "notification",
])

/** Draws a question of the tool `ask`, whatever legacy kind it came as. */
export const QUESTION_RENDERER = "kt.question"

export function legacyRendererId(kind) {
  return `kt.${kind}`
}

/** Legacy kind of a renderer id, or ``null`` when it is not a legacy id. */
export function legacyKindOf(renderer) {
  if (typeof renderer !== "string" || !renderer.startsWith("kt.")) return null
  const kind = renderer.slice(3)
  return LEGACY_KINDS.includes(kind) ? kind : null
}

const ENDINGS = ["replied", "superseded", "timedOut", "cancelled"]

/** Whether a chat message is a question that still waits for its answer. */
export function isOpenQuestion(message) {
  return (
    message.role === "ui_event" &&
    message.interactive === true &&
    !ENDINGS.some((flag) => message[flag] === true)
  )
}

/** The widget of a legacy UI event; `awayAt` names the machine that gets its answer later, `machine` another one it comes from. */
export function widgetFromLegacyMessage(message, awayAt = "", machine = "") {
  const resolution = {
    replied: message.replied === true,
    superseded: message.superseded === true,
    timedOut: message.timedOut === true,
    cancelled: message.cancelled === true,
    repliedActionId: message.repliedActionId || "",
    repliedValues: message.repliedValues || null,
    // Who answered in the user's place, as a Gem or an outside agent.
    repliedBy: message.repliedBy || "",
    // How a question of `ask` ended that was not answered: `settled` or `replaced`.
    ended: message.ended || "",
    awayAt: message.interactive === true ? awayAt : "",
    // Whether the answer given here has yet to be sent, and the machine the server holds it for.
    waits: message.answerWaits === true,
    waitsFor: message.answerWaitsFor || "",
  }
  return {
    id: message.eventId,
    renderer: message.payload?.question_id
      ? QUESTION_RENDERER
      : legacyRendererId(message.uiEventType),
    version: 1,
    title: "",
    spec: message.payload || {},
    state: {},
    surface: "chat",
    machine,
    interactive: message.interactive === true,
    awaiting: message.interactive === true && !ENDINGS.some((flag) => resolution[flag]),
    closed: ENDINGS.some((flag) => resolution[flag]),
    fallback: "",
    resolution,
  }
}

export function widgetFromMessage(message) {
  if (message.role === "ui_event") return widgetFromLegacyMessage(message)
  return {
    id: message.eventId,
    renderer: message.renderer || "",
    version: message.version || 1,
    title: message.title || "",
    spec: message.spec ?? null,
    state: message.state || {},
    surface: message.surfaceOverride || message.surface || "chat",
    interactive: message.interactive === true,
    awaiting: message.awaiting === true && !message.closed,
    closed: message.closed === true,
    fallback: message.fallback || "",
    lastAck: message.lastAck || null,
  }
}
