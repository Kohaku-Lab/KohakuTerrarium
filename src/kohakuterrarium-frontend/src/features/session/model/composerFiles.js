/**
 * What is attached to the drafts of a session's conversations, kept with the
 * chat store, so that files stay with the text they were added to.
 */

import { computed, shallowReactive, watch } from "vue"

const NONE = Object.freeze([])
// Added while no conversation was open yet; the one that opens takes them.
const EARLY = ""

const kept = (chat) => (chat.composerFilesByTab ||= shallowReactive({}))

/** The attachments of the conversation `tab()` names, as a ref. */
export function composerFiles(chat, tab) {
  return computed({
    get: () => kept(chat)[tab() || EARLY] || NONE,
    set(list) {
      const key = tab() || EARLY
      if (list.length) kept(chat)[key] = list
      else delete kept(chat)[key]
    },
  })
}

export const hasComposerFiles = (chat) => Object.keys(kept(chat)).length > 0

/** Give the first conversation that opens what was added before there was one. */
export function followEarlyFiles(chat) {
  watch(
    () => chat.activeTab,
    (tab) => {
      const early = kept(chat)[EARLY]
      if (!tab || !early) return
      delete kept(chat)[EARLY]
      kept(chat)[tab] = [...(kept(chat)[tab] || []), ...early]
    },
    { flush: "sync" },
  )
}
