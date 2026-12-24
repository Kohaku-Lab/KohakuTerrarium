import { beforeEach, describe, expect, it } from "vitest"
import { markRaw } from "vue"

import {
  LEGACY_RENDERER_IDS,
  findWidgetRenderer,
  helloRenderers,
  widgetRenderers,
} from "@/ext/kinds/widgets"

import {
  ensureBuiltinWidgetRenderers,
  provideBuiltinViews,
  resetBuiltinWidgetRenderers,
} from "./builtin"

const ALL = [...LEGACY_RENDERER_IDS, "kt.app", "kt.question", "kt.ui"]

beforeEach(() => {
  widgetRenderers.clear()
  resetBuiltinWidgetRenderers()
})

describe("built-in widget renderers", () => {
  it("announces the renderers before what draws them is loaded", () => {
    ensureBuiltinWidgetRenderers()
    expect([...widgetRenderers.keys()].sort()).toEqual([...ALL].sort())
    expect(helloRenderers()).toMatchObject({ "kt.app": 1, "kt.ui": 1 })
  })

  it("gives the components to renderers registered before and after", () => {
    const Early = { render: () => null }
    const Late = { render: () => null }
    ensureBuiltinWidgetRenderers()
    provideBuiltinViews({ "kt.card": Early })
    expect(findWidgetRenderer("kt.card").component).toBe(Early)
    widgetRenderers.clear()
    resetBuiltinWidgetRenderers()
    provideBuiltinViews({ "kt.card": Late })
    ensureBuiltinWidgetRenderers()
    expect(findWidgetRenderer("kt.card").component).toBe(Late)
  })

  it("leaves a renderer the host registered first alone", () => {
    const Host = markRaw({ render: () => null })
    widgetRenderers.set("kt.app", { id: "kt.app", key: "host", component: Host })
    ensureBuiltinWidgetRenderers()
    provideBuiltinViews({ "kt.app": { render: () => null } })
    expect(findWidgetRenderer("kt.app").component).toBe(Host)
  })
})
