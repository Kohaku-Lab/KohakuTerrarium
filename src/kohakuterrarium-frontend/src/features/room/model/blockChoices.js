/**
 * What the user chose in the `<ui>` blocks of channel messages, kept in this
 * browser. It offers the calls `AssistantText` makes to its `uiStore`; the
 * address of a block is `{ tab: message id, turn: part, branch: 0 }`.
 */

import { shallowReactive } from "vue"

import { readLocalJsonPref, writeLocalJsonPref } from "@/platform/prefs/uiPrefs"

const KEY = "kt.room.choices"
const KEEP_MESSAGES = 200

const saved = readLocalJsonPref(KEY, [])
/** Message id -> block key -> state; the message changed last comes last. */
const choices = shallowReactive(new Map(Array.isArray(saved) ? saved : []))

const blockKey = (turn, branch, block) => `${turn}:${branch}:${block}`

export const blockChoices = {
  inlineUiStateOf(message, turn, branch, block) {
    return choices.get(message)?.[blockKey(turn, branch, block)] || null
  },
  setInlineUiState(message, turn, branch, block, patch) {
    const key = blockKey(turn, branch, block)
    const blocks = choices.get(message) || {}
    choices.delete(message)
    choices.set(message, { ...blocks, [key]: { ...blocks[key], ...patch } })
    for (const oldest of choices.keys()) {
      if (choices.size <= KEEP_MESSAGES) break
      choices.delete(oldest)
    }
    writeLocalJsonPref(KEY, [...choices])
  },
  holdInlineUiState() {},
  claimInlineUiState() {},
}
