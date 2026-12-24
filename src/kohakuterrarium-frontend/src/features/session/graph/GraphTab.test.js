import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h, reactive, ref } from "vue"

vi.mock("@/features/graph/GraphSurface.vue", () => ({
  default: {
    name: "GraphSurface",
    props: { storeKey: String, sessionId: String, lockSession: Boolean },
    template: "<div data-test='surface' />",
  },
}))

import GraphTab from "./GraphTab.vue"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { SESSION_TABS } from "@/features/session/model/sessionModel"
import { TABS } from "@/features/session/model/registry"

function mountTab(instance) {
  const chat = reactive({ activeTab: "root", _rootSourceName: "lead", openTab: vi.fn() })
  let ctx
  const Host = defineComponent({
    setup() {
      ctx = provideSessionV2(
        createSessionV2({ instance: ref(instance), instanceId: ref("g1"), chat }),
      )
      ctx.setTab("graph")
      return () => h(GraphTab)
    },
  })
  return { wrapper: mount(Host), chat, ctx: () => ctx }
}

beforeEach(() => setActivePinia(createPinia()))

describe("GraphTab", () => {
  it("is a whole-page session tab right after Chat", () => {
    expect(SESSION_TABS.map((s) => s.id).slice(0, 2)).toEqual(["chat", "graph"])
    expect(TABS.graph).toBeTruthy()
  })

  it("shows the live graph locked to this session", () => {
    const { wrapper } = mountTab({ id: "g1", graph_id: "g1" })
    const surface = wrapper.findComponent({ name: "GraphSurface" })
    expect(surface.props()).toEqual({
      storeKey: "v2-tab:g1",
      sessionId: "g1",
      lockSession: true,
    })
  })
})
