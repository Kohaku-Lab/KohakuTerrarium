/**
 * Registers the ``kt.view`` renderer: proposals to change a view the
 * window shows. The proposal bar on the view is its UI, so the chat draws
 * nothing for these widgets in any window. Only the dashboard registers
 * it, since only the dashboard mounts adjustable views.
 */

import { onViewWidgetAck, onViewWidgetClose, onViewWidgetOpen } from "./viewController.js"
import { findWidgetRenderer, registerWidgetRenderer } from "@/ext/kinds/chat/widgets.js"

// The registry requires a component; ``hidden`` keeps it from ever being drawn.
const Placeholder = { name: "KtViewPlaceholder", render: () => null }

export function registerViewWidgetRenderer() {
  if (findWidgetRenderer("kt.view")) return
  registerWidgetRenderer("kt.view", Placeholder, {
    key: "builtin",
    trust: "builtin",
    version: 1,
    surfaces: ["chat"],
    onOpen: onViewWidgetOpen,
    onClose: onViewWidgetClose,
    onAck: onViewWidgetAck,
    hidden: () => true,
  })
}
