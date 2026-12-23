/**
 * Extension panels in the session dock.
 *
 * Every ``panel`` opens as the dock's floating widget and can be pinned to the
 * side view like the built-in ones. One declared with ``dock: true`` has its own
 * dock button; the others are in the dock's "More" menu. ``dockPanels`` maps the
 * contribution key to its host component.
 */

import { markRaw, reactive } from "vue"

export const dockPanels = reactive(new Map())

export function registerDockPanel({ key, label, icon, order, component, button = false }) {
  dockPanels.set(key, {
    key,
    label: label || key,
    icon: icon || "i-carbon-apps",
    order: Number.isFinite(order) ? order : 100,
    component: markRaw(component),
    button,
  })
}

export function clearDockPanels() {
  dockPanels.clear()
}

/** Every panel in display order; `button` says whether it has its own dock button. */
export function dockPanelList() {
  return [...dockPanels.values()].sort((a, b) => a.order - b.order)
}

/** Component of a dock panel, or ``null``. */
export function dockPanelComponent(id) {
  return dockPanels.get(id)?.component || null
}

/** Title for a widget id: the panel's label for a dock panel, else ``fallback()``. */
export function dockPanelTitle(id, fallback) {
  return dockPanels.get(id)?.label ?? fallback()
}
