/** The questions of one session, as its page shows them. Pure functions. */

import { approvalOf } from "@/components/shell/touch/waiting/approval"

/** Of everything that waits, what waits in this session. */
export const asksOf = (items, sessionId, scope) =>
  items.filter((item) => item.sessionId === sessionId || (item.scope && item.scope === scope))

/** Who waits, each creature once. */
export const waitersOf = (asks) => [...new Set(asks.map((ask) => ask.who))]

/**
 * The one question the dock shows, and how: `{ ask, as: "card" | "line" }` or
 * null. An approval of the open conversation comes first and gets the card;
 * `opened` names a question the user opened, `closed` those put away. In
 * `tight` space, and for other questions, it is always a line. A question that
 * the transcript shows on the screen (`onScreen`) needs none.
 */
export function dockAsk(asks, { who, opened = "", closed = [], tight = false, onScreen = false }) {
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
