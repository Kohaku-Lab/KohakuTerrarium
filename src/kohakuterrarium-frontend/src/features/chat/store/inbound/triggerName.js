/** What a trigger is called for the user; `builtins/command_words/trigger.py` says the same in a terminal. */

/** The `type` of a config, the class and the event of what KT brings along. */
const KINDS = {
  timer: "timer",
  TimerTrigger: "timer",
  schedule: "schedule",
  SchedulerTrigger: "schedule",
  happening: "happening",
  HappeningTrigger: "happening",
  channel: "channel",
  ChannelTrigger: "channel",
  context: "context",
  context_update: "context",
  ContextUpdateTrigger: "context",
}

/** A kind of trigger in the user's words; one that KT does not know stays. */
export const triggerKind = (t, kind) =>
  Object.hasOwn(KINDS, kind) ? t(`trigger.kind.${KINDS[kind]}`) : kind || ""

const numberOf = (made) => (made[2] || "").replace("_", " ")

/**
 * The name the user gave a trigger, else what it is: KT makes the ids of those
 * that nobody named. `kind` is its class or the type of its event; the name is
 * empty when neither says anything. From the second of a kind on it has a number.
 */
export function triggerName(t, id, kind = "") {
  const byType = /^(.+)_builtin(_\d+)?$/.exec(id || "")
  if (byType) return triggerKind(t, byType[1]) + numberOf(byType)
  const byClass = /^(?:custom|package)_([A-Z]\w*?)(_\d+)?$/.exec(id || "")
  if (byClass) return byClass[1] + numberOf(byClass)
  return /^trigger_[0-9a-f]{8}$/.test(id || "") ? triggerKind(t, kind) : id || ""
}

/** What the row of a fired trigger names. */
export const firedName = (t, message) =>
  message.triggerName && message.content === message.triggerName
    ? triggerName(t, message.triggerName, message.triggerKind)
    : message.content
