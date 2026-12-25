import { shallowRef } from "vue"

/**
 * What draws the conversation of a loaded session; null until the shell gives it. Its props are
 * `sessionId`, `revision`, `mendText` (gives `mend`) and `listening` (with the slot `silent`).
 */
export const loadedChat = shallowRef(null)

export const talkWith = (component) => (loadedChat.value = component)
