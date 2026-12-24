import { shallowRef } from "vue"

/**
 * What draws the conversation of an opened node; null until the shell gives it. Its props are
 * `sessionId`, `creature` or `channel`, `sample`, and `box`, the size of the node.
 */
export const nodeConversation = shallowRef(null)

export const drawConversationsWith = (component) => (nodeConversation.value = component)
