/**
 * Registers the ``kt.view`` renderer: a creature shows something else in the window its
 * user wrote in. The view with its line is the interface, so the chat draws nothing for
 * these widgets in any window. Only the dashboard registers it, since only the dashboard
 * has views that can change.
 */

import { onViewWidgetClose, onViewWidgetOpen } from "./viewController.js"
import { findWidgetRenderer, registerWidgetRenderer } from "@/ext/kinds/chat/widgets.js"

// The registry requires a component; ``hidden`` keeps it from ever being drawn.
const Placeholder = { name: "KtViewPlaceholder", render: () => null }

export function registerViewWidgetRenderer() {
  if (findWidgetRenderer("kt.view")) return
  registerWidgetRenderer("kt.view", Placeholder, {
    key: "builtin",
    trust: "builtin",
    version: 2,
    surfaces: ["chat"],
    onOpen: onViewWidgetOpen,
    onClose: onViewWidgetClose,
    hidden: () => true,
  })
}
