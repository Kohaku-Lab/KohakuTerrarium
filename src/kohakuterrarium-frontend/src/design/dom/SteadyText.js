import { createTextVNode } from "vue"

/**
 * A text that changes at the end of a conversation, as one that counts. Its node stays: an element
 * whose text is replaced is empty for a moment, and WebKit on macOS moves the view up for it.
 */
export const SteadyText = ({ text }) => createTextVNode(text)
SteadyText.props = ["text"]
