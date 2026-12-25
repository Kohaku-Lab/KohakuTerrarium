import { shallowRef } from "vue"

/** What draws the conversation of a loaded session; null until the shell gives it. Its props are `sessionId` and `revision`. */
export const loadedChat = shallowRef(null)

export const talkWith = (component) => (loadedChat.value = component)
