/**
 * Inline ``<ui>`` block state for the chat store.
 *
 * A block is addressed by its reply's turn and branch plus a block id (the
 * FNV-1a hash of its source and its occurrence; see ``ktui/blockId.js``).
 * State recorded in the session arrives as ``inline_ui_state`` events in the
 * history and as live frames; local edits are debounced and sent as
 * ``inline_ui_state`` frames. Edits made before the reply has a turn are held
 * per block id and claimed once the block is addressable.
 */

import { markRaw } from "vue"

import { OwnStates } from "./ownStates"

export const INLINE_UI_STATE_DEBOUNCE_MS = 400

export function inlineUiKey(turn, branch, block) {
  return `${turn}:${branch}:${block}`
}

function isAddress(turn, branch, block) {
  return (
    Number.isInteger(turn) && Number.isInteger(branch) && typeof block === "string" && block !== ""
  )
}

/** ``patch`` over ``state`` as the server merges it: UI-only state per node path. */
function mergeState(state, patch) {
  const merged = { ...state, ...patch }
  if (state?.__ui && patch?.__ui) merged.__ui = { ...state.__ui, ...patch.__ui }
  return merged
}

/** The latest recorded state per block key in a session event list. */
export function inlineUiStatesFromEvents(events) {
  const out = {}
  for (const evt of events || []) {
    if (evt?.type !== "inline_ui_state") continue
    if (!isAddress(evt.ui_turn, evt.ui_branch, evt.block)) continue
    if (!evt.state || typeof evt.state !== "object") continue
    out[inlineUiKey(evt.ui_turn, evt.ui_branch, evt.block)] = { ...evt.state }
  }
  return out
}

/** Store actions; spread into the chat store's ``actions``. */
export const inlineUiActions = {
  /** The known state of one block, or ``null``. */
  inlineUiStateOf(tab, turn, branch, block) {
    if (!isAddress(turn, branch, block)) return null
    return this.inlineUiStateByTab[tab]?.[inlineUiKey(turn, branch, block)] || null
  },

  /** Merge ``patch`` into a block's state now and send it, debounced per block. */
  setInlineUiState(tab, turn, branch, block, patch) {
    if (!tab || !isAddress(turn, branch, block) || !patch || typeof patch !== "object") return
    const key = inlineUiKey(turn, branch, block)
    const states = this.inlineUiStateByTab[tab] || (this.inlineUiStateByTab[tab] = {})
    states[key] = mergeState(states[key], patch)
    this._ownInlineUiStates ??= markRaw(new OwnStates(INLINE_UI_STATE_DEBOUNCE_MS, mergeState))
    this._ownInlineUiStates.change(tab, key, patch, (state, confirm) =>
      this._sendWidgetFrame({
        type: "inline_ui_state",
        target: tab,
        ui_turn: turn,
        ui_branch: branch,
        block,
        state,
        confirm,
      }),
    )
  },

  /** Keep edits of a block whose reply has no turn yet. */
  holdInlineUiState(tab, block, patch) {
    if (!tab || typeof block !== "string" || !patch || typeof patch !== "object") return
    if (!this._inlineUiHeld) this._inlineUiHeld = markRaw(new Map())
    const key = `${tab}|${block}`
    this._inlineUiHeld.set(key, mergeState(this._inlineUiHeld.get(key), patch))
  },

  /** Move held edits onto the now-addressable block and send them. */
  claimInlineUiState(tab, turn, branch, block) {
    const key = `${tab}|${block}`
    const held = this._inlineUiHeld?.get(key)
    if (!held) return
    this._inlineUiHeld.delete(key)
    this.setInlineUiState(tab, turn, branch, block, held)
  },

  /** Adopt recorded block state from a (re)loaded event list. */
  _adoptInlineUiStates(tab, events) {
    const recorded = inlineUiStatesFromEvents(events)
    if (!Object.keys(recorded).length) return
    this.inlineUiStateByTab[tab] = { ...this.inlineUiStateByTab[tab], ...recorded }
    this._keepOwnInlineUiStates(tab)
  },

  /** Adopt the state of blocks nothing later is known of, from an older page. */
  _adoptOlderInlineUiStates(tab, events) {
    const known = this.inlineUiStateByTab[tab]
    this.inlineUiStateByTab[tab] = { ...inlineUiStatesFromEvents(events), ...known }
  },

  /** Lay what this page set over what the history or the server says. */
  _keepOwnInlineUiStates(tab) {
    const states = this.inlineUiStateByTab[tab]
    for (const [key, own] of this._ownInlineUiStates?.of(tab) || [])
      states[key] = mergeState(states[key], own)
  },

  /** ``inline_ui_state`` frame from another client. */
  _handleInlineUiState(source, data) {
    if (!source || !isAddress(data?.ui_turn, data?.ui_branch, data?.block)) return
    if (!data.state || typeof data.state !== "object") return
    const states = this.inlineUiStateByTab[source] || (this.inlineUiStateByTab[source] = {})
    const key = inlineUiKey(data.ui_turn, data.ui_branch, data.block)
    states[key] = { ...data.state }
    this._ownInlineUiStates?.settle(source, key)
    this._keepOwnInlineUiStates(source)
  },

  _clearInlineUiTimers() {
    this._ownInlineUiStates?.flush()
    this._ownInlineUiStates?.clear()
    this._inlineUiHeld?.clear()
  },
}
