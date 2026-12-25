import { expect, it } from "vitest"

import { LEGACY_RENDERER_IDS, findWidgetRenderer } from "@/ext/kinds/chat/widgets"

import { BUILTIN_KEY, ensureBuiltinWidgetRenderers } from "./builtin"
import "./WidgetBlock.vue"

it.each([...LEGACY_RENDERER_IDS, "kt.app", "kt.ui"])(
  "%s has its component once a chat surface is loaded",
  (id) => {
    ensureBuiltinWidgetRenderers()
    const entry = findWidgetRenderer(id)
    expect(entry.key).toBe(BUILTIN_KEY)
    // The stand-in for a missing view is a bare function; a real one has a setup.
    expect(entry.component.setup).toBeTypeOf("function")
  },
)
