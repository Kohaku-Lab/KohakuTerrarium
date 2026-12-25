/**
 * Built-in widget renderers that ship with the dashboard.
 *
 * ``ensureBuiltinWidgetRenderers`` is idempotent; the chat store calls it
 * before the first ``client_hello`` and ``WidgetBlock`` before the first
 * lookup, so both the dashboard and the shared chat package see them. An id a
 * host registered first (the VS Code ``kt.app`` stand-in) is left to the host.
 * The components come from ``builtinViews.js``, which the chat surfaces load:
 * the store announces renderers without pulling in what draws them.
 */

import { markRaw } from "vue"

import { ASKS_SIGN } from "@/design/signs"
import { findWidgetRenderer, registerWidgetRenderer } from "@/ext/kinds/chat/widgets.js"
import { LEGACY_CHROME } from "./legacy/legacyShared.js"
import { QUESTION_RENDERER } from "@/state/message/widgetModel.js"

export const BUILTIN_KEY = "builtin"

const LEGACY_IDS = Object.keys(LEGACY_CHROME)

/** Drawn for a renderer whose view is not provided. */
const NoView = () => null

const views = {}
const viewOf = (id) => views[id] || NoView

let registered = false

export function ensureBuiltinWidgetRenderers() {
  if (registered) return
  registered = true
  for (const id of LEGACY_IDS) {
    registerWidgetRenderer(id, viewOf(id), {
      key: BUILTIN_KEY,
      trust: "builtin",
      surfaces: ["chat"],
      ...LEGACY_CHROME[id],
    })
  }
  if (!findWidgetRenderer("kt.app"))
    registerWidgetRenderer("kt.app", viewOf("kt.app"), {
      key: BUILTIN_KEY,
      trust: "sandboxed",
      version: 1,
      surfaces: ["chat", "canvas"],
      summary: (widget) => widget.title || "App",
      icon: () => "i-carbon-application-web text-warm-500",
    })
  registerWidgetRenderer(QUESTION_RENDERER, viewOf(QUESTION_RENDERER), {
    key: BUILTIN_KEY,
    trust: "builtin",
    surfaces: ["chat"],
    announce: false,
    icon: () => ASKS_SIGN,
    summary: (w) => w.spec?.title || "",
    bare: () => true,
  })
  registerWidgetRenderer("kt.ui", viewOf("kt.ui"), {
    key: BUILTIN_KEY,
    trust: "builtin",
    version: 1,
    surfaces: ["chat", "canvas"],
    icon: () => "i-carbon-dashboard text-iolite",
    summary: (w) => w.title || "Widget",
    bare: (w) => w.spec?.layout === "line",
  })
}

/** Give the built-in renderers their components, registered already or not. */
export function provideBuiltinViews(components) {
  for (const [id, component] of Object.entries(components)) {
    views[id] = markRaw(component)
    const entry = findWidgetRenderer(id)
    if (entry?.key === BUILTIN_KEY) entry.component = views[id]
  }
}

/** Forget the one-time registration flag (tests that clear the registry). */
export function resetBuiltinWidgetRenderers() {
  registered = false
}
