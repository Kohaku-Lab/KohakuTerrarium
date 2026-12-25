/**
 * Extension panels in the session dock.
 *
 * Every ``panel`` opens as the dock's floating widget and can be pinned to the
 * side view like the built-in ones. One declared with ``dock: true`` has its own
 * dock button; the others are in the dock's "More" menu. ``dockPanels`` maps the
 * contribution key to its host component.
 */

import { markRaw, reactive } from "vue"

import { translate } from "@/platform/i18n/i18n"
import { useLocaleStore } from "@/platform/i18n/locale"

export const dockPanels = reactive(new Map())

const labelOf = ({ label, labelKey }) =>
  labelKey ? translate(useLocaleStore().locale, labelKey) : label

/** `labelKey` names the text of a panel of KT itself, shown in the reader's language. */
export function registerDockPanel({
  key,
  label,
  labelKey = "",
  icon,
  order,
  component,
  button = false,
}) {
  dockPanels.set(key, {
    key,
    label: label || key,
    labelKey,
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
  return [...dockPanels.values()]
    .sort((a, b) => a.order - b.order)
    .map((panel) => ({ ...panel, label: labelOf(panel) }))
}

/** Component of a dock panel, or ``null``. */
export function dockPanelComponent(id) {
  return dockPanels.get(id)?.component || null
}

/** Title for a widget id: the panel's label for a dock panel, else ``fallback()``. */
export function dockPanelTitle(id, fallback) {
  const panel = dockPanels.get(id)
  return panel ? labelOf(panel) : fallback()
}
