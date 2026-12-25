/** The questions of one session, as its page shows them. Pure functions. */

import { approvalOf } from "@/state/waiting/approval"
import { creaturesOf } from "@/state/waiting/shownWho"

/** Of everything that waits, what waits in this session. */
export const asksOf = (items, sessionId, scope) =>
  items.filter((item) => item.sessionId === sessionId || (item.scope && item.scope === scope))

/** Who waits, each creature once. */
export const waitersOf = (asks) => [...new Set(asks.flatMap(creaturesOf))]

/**
 * What the mark of a creature in `state` says: "waiting" while it stands still for the user
 * (`waits`), "asked" while it rests with a question left open (`asked`), else its state.
 */
export function markOf(state, { waits, asked }) {
  if (waits) return "waiting"
  return asked && state === "idle" ? "asked" : state
}

/** Whether `mark` is a question mark. */
export const isAsking = (mark) => mark === "waiting" || mark === "asked"

/**
 * The one question the dock shows, and how: `{ ask, as: "card" | "line" }` or
 * null. An approval of the open conversation comes first and gets the card;
 * `opened` names a question the user opened, `closed` those put away. In
 * `tight` space, and for other questions, it is always a line. A question that
 * the transcript shows on the screen (`onScreen`) needs none, nor what a restart cut off of
 * the open conversation, which says so above its input.
 */
export function dockAsk(all, { who, opened = "", closed = [], tight = false, onScreen = false }) {
  const asks = all.filter((ask) => !ask.cutOff || !creaturesOf(ask).includes(who))
  const mine = asks.filter((ask) => ask.who === who)
  const others = asks.filter((ask) => ask.who !== who)
  const shown = [...mine, ...others].filter(
    (ask) => ask.who !== who || approvalOf(ask.message) || (ask.message && !onScreen),
  )
  const ask =
    shown.find((a) => a.key === opened) ||
    shown.find((a) => a.who === who && approvalOf(a.message)) ||
    shown[0]
  if (!ask) return null
  const card =
    !tight &&
    Boolean(approvalOf(ask.message)) &&
    !closed.includes(ask.key) &&
    (ask.who === who || ask.key === opened)
  return { ask, as: card ? "card" : "line" }
}
