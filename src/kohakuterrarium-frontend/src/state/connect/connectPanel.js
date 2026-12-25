/** The panel that connects Claude Code, Codex, agy and others, for places that stand before it in the order. */

import { shallowRef } from "vue"

/** The component, or null in a page without it. */
export const connectPanel = shallowRef(null)

export function registerConnectPanel(component) {
  connectPanel.value = component
}
