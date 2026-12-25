/**
 * The one multiplexed push socket (``/ws/extensions/owner``) per host.
 *
 * Every owner subscription on the page shares it. Subscriptions are
 * re-sent after a reconnect; the socket closes when the last one ends
 * or the host changes.
 */

import { lastingSocket } from "@/platform/ws/lastingSocket"
import { openSocket } from "@/platform/ws/wsUrl"

const PATH = "/ws/extensions/owner"

let _factory = openSocket
let _seq = 0
const _subs = new Map()
// What was pushed since the last socket ended is missed.
let _gap = false
const _line = lastingSocket(() => _factory(PATH), {
  opened() {
    for (const [id, sub] of _subs) _line.send(subscribeMessage(id, sub.params))
    if (_gap) readAgain()
    _gap = false
  },
  closed: () => (_gap = _subs.size > 0),
  message: ({ data }) => take(data),
})

/** Replace the WebSocket constructor; for tests. */
export function setOwnerSocketFactory(factory) {
  _factory = factory || openSocket
}

function subscribeMessage(id, params) {
  return {
    op: "subscribe",
    id,
    owner: params.owner,
    session_id: params.sessionId || "",
    creature_id: params.creatureId || "",
  }
}

/** Every subscriber re-reads its state: pushes were lost. */
function readAgain() {
  for (const sub of _subs.values()) sub.onMessage({ type: "overflow" })
}

function take(raw) {
  let message
  try {
    message = JSON.parse(raw)
  } catch (_err) {
    return
  }
  if (message?.type === "overflow") return readAgain()
  _subs.get(message?.id)?.onMessage(message)
}

/**
 * Subscribe to an owner's pushes. ``onMessage`` receives server frames
 * (``subscribed`` / ``event`` / ``error``). Returns an unsubscribe function.
 */
export function subscribeOwner(params, onMessage) {
  const id = `s${++_seq}`
  _subs.set(id, { params, onMessage })
  _line.send(subscribeMessage(id, params))
  _line.open()
  return () => {
    if (!_subs.delete(id)) return
    _line.send({ op: "unsubscribe", id })
    if (!_subs.size) closeOwnerSocket()
  }
}

/** Close the socket and forget every subscription (host switch). */
export function closeOwnerSocket({ forget = false } = {}) {
  if (forget) _subs.clear()
  _line.close()
}

export function ownerSubscriptionCount() {
  return _subs.size
}
