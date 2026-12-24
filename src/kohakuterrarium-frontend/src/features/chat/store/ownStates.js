/** How long after sending a history read may still lack a state. */
export const OWN_STATE_SETTLE_MS = 5000

const mergeFlat = (state, patch) => ({ ...state, ...patch })

/**
 * State the user of this page has set and the history may not hold yet, per
 * tab and id. A change is sent debounced, and stays here to be laid over what
 * the server or the history says until it has settled.
 */
export class OwnStates {
  constructor(debounceMs, merge = mergeFlat) {
    this._debounceMs = debounceMs
    this._merge = merge
    this._entries = new Map()
  }

  /** Merge ``patch`` into one state; ``send`` gets everything not sent yet. */
  change(tab, id, patch, send) {
    const key = `${tab}|${id}`
    const known = this._entries.get(key)
    clearTimeout(known?.timer)
    const entry = {
      tab,
      id,
      state: this._merge(known?.state, patch),
      unsent: this._merge(known?.unsent, patch),
      send,
    }
    entry.timer = setTimeout(() => {
      send(entry.unsent)
      entry.unsent = null
      entry.timer = setTimeout(() => this._entries.delete(key), OWN_STATE_SETTLE_MS)
    }, this._debounceMs)
    this._entries.set(key, entry)
  }

  /** Send now what still waits for that. */
  flush() {
    for (const entry of this._entries.values()) {
      clearTimeout(entry.timer)
      if (entry.unsent) entry.send(entry.unsent)
    }
    this._entries.clear()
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
  }
}
