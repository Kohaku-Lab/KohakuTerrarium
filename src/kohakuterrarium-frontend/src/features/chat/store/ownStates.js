/** How long after sending a history read may still lack a state. */
export const OWN_STATE_SETTLE_MS = 5000

const mergeFlat = (state, patch) => ({ ...state, ...patch })
let sendings = 0

// Those with something in them: what was not sent yet goes before the page does. A phone
// may end a page that is not in front without another word.
const inUse = new Set()
const flushAll = () => inUse.forEach((states) => states.flush())
globalThis.window?.addEventListener("pagehide", flushAll)
globalThis.document?.addEventListener("visibilitychange", () => document.hidden && flushAll())

/**
 * State the user of this page has set and the history may not hold yet, per
 * tab and id. A change is sent debounced, and stays here to be laid over what
 * the server or the history says until it has settled. What the server has not
 * confirmed is kept, so that it can go again after the connection was lost.
 */
export class OwnStates {
  constructor(debounceMs, merge = mergeFlat) {
    this._debounceMs = debounceMs
    this._merge = merge
    this._entries = new Map()
  }

  /** Merge ``patch`` into one state; ``send(state, confirm)`` gets everything not confirmed yet. */
  change(tab, id, patch, send) {
    const key = `${tab}|${id}`
    const known = this._entries.get(key)
    clearTimeout(known?.timer)
    const entry = {
      tab,
      id,
      state: this._merge(known?.state, patch),
      unsent: this._merge(known?.unsent, patch),
      unconfirmed: known?.unconfirmed || null,
      confirm: known?.confirm || "",
      send,
    }
    entry.timer = setTimeout(() => this._send(key, entry), this._debounceMs)
    this._entries.set(key, entry)
    inUse.add(this)
  }

  _send(key, entry) {
    clearTimeout(entry.timer)
    entry.unconfirmed = this._merge(entry.unconfirmed, entry.unsent)
    entry.unsent = null
    entry.confirm = `${Date.now().toString(36)}-${(sendings += 1)}`
    entry.send(entry.unconfirmed, entry.confirm)
    entry.timer = setTimeout(() => {
      entry.timer = null
      if (!entry.unconfirmed) this._entries.delete(key)
    }, OWN_STATE_SETTLE_MS)
  }

  /** The server has written what was sent as ``confirm``. */
  confirmed(confirm) {
    for (const [key, entry] of this._entries) {
      if (entry.confirm !== confirm) continue
      entry.unconfirmed = null
      if (!entry.timer) this._entries.delete(key)
    }
  }

  /** Send now what waits for that. */
  flush() {
    for (const [key, entry] of this._entries) if (entry.unsent) this._send(key, entry)
  }

  /** Send everything that is not confirmed once more, over a new connection. */
  sendAgain() {
    for (const [key, entry] of this._entries)
      if (entry.unsent || entry.unconfirmed) this._send(key, entry)
  }

  /** ``[id, state]`` of everything set in ``tab`` that has not settled. */
  of(tab) {
    return [...this._entries.values()]
      .filter((entry) => entry.tab === tab)
      .map((entry) => [entry.id, entry.state])
  }

  /** The server has a newer state than the one sent, or refused it. */
  settle(tab, id) {
    const key = `${tab}|${id}`
    const entry = this._entries.get(key)
    if (!entry || entry.unsent) return
    clearTimeout(entry.timer)
    this._entries.delete(key)
  }

  clear() {
    for (const { timer } of this._entries.values()) clearTimeout(timer)
    this._entries.clear()
    inUse.delete(this)
  }
}
