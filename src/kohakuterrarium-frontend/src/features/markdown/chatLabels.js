/**
 * The words on the parts of a message that this package draws itself. A host
 * with languages installs a translator for its app; without one they are English.
 */

import { inject } from "vue"

const CHAT_LABELS_KEY = Symbol("kt-chat-labels")

export const ENGLISH_CHAT_LABELS = {
  "chat.openInCanvas": "Open in canvas",
  "chat.copy": "Copy",
  "chat.copyDone": "Copied!",
  "chat.drawing": "Drawing",
}

/** ``translate(key)`` answers in the language of the moment, reactively. */
export function installChatLabels(app, translate) {
  app.provide(CHAT_LABELS_KEY, translate)
}

export function useChatLabels() {
  return inject(CHAT_LABELS_KEY, null) || ((key) => ENGLISH_CHAT_LABELS[key])
}
