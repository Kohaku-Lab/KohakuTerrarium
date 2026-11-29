/**
 * Registers the ``kt.view`` renderer: proposals to change a view the
 * window shows. Only the dashboard registers it, since only the dashboard
 * mounts adjustable views; a host without views never announces it.
 */

import ViewStub from "./ViewStub.vue"
import { isOwnedProposal, onViewWidgetClose, onViewWidgetOpen } from "./viewController.js"
import { findWidgetRenderer, registerWidgetRenderer } from "../../../../ext/widgets.js"

export function registerViewWidgetRenderer() {
  if (findWidgetRenderer("kt.view")) return
  registerWidgetRenderer("kt.view", ViewStub, {
    key: "builtin",
    trust: "builtin",
    version: 1,
    surfaces: ["chat"],
    onOpen: onViewWidgetOpen,
    onClose: onViewWidgetClose,
    hidden: (widget) => !isOwnedProposal(widget),
    summary: () => "View change",
    icon: () => "i-carbon-magic-wand text-warm-400",
  })
}
