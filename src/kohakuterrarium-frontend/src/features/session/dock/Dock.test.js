import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h, reactive, ref } from "vue"

vi.mock("@/features/session/model/useSessionDrives", () => ({
  useSessionDrives: () => ({ store: { order: [] } }),
}))
vi.mock("@/features/session/model/status/useUsage", async () => {
  const { ref } = await import("vue")
  return {
    useUsage: () => ({ totalTokens: ref(0) }),
    useContextFill: () => ({ activeContext: ref(null) }),
  }
})

import Dock from "./Dock.vue"
import { provideSessionCanvas } from "@/features/session/model/canvas/sessionCanvas"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { clearDockPanels, registerDockPanel } from "@/ext/kinds/dockPanels"

function mountDock(instance = {}) {
  let ctx
  const Host = defineComponent({
    setup() {
      ctx = provideSessionV2(
        createSessionV2({
          instance: ref({ id: "g1", ...instance }),
          instanceId: ref("g1"),
          chat: reactive({ runningJobs: {} }),
        }),
      )
      provideSessionCanvas(ctx, { phone: ref(false) })
      return () => h(Dock)
    },
  })
  return { wrapper: mount(Host), ctx: () => ctx }
}

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
})

describe("Dock with a creature's screen", () => {
  it("leads to the screen beside the chat and back, and leaves More without it", async () => {
    const { wrapper, ctx } = mountDock({
      creatures: [
        { name: "alice", screens: [] },
        { name: "bob", screens: ["android"] },
      ],
    })
    const button = wrapper.get("[data-test='v2-dock-screen']")
    await button.trigger("click")
    expect(ctx().side.value.kind).toBe("screen")
    await button.trigger("click")
    expect(ctx().side.value).toBe(null)
    await wrapper.get("[data-test='v2-dock-more']").trigger("click")
    expect(wrapper.find("[data-test='v2-more-screen']").exists()).toBe(false)
    expect(
      mountDock({ creatures: [{ name: "alice", screens: [] }] })
        .wrapper.find("[data-test='v2-dock-screen']")
        .exists(),
    ).toBe(false)
  })
})

describe("Dock extension panels", () => {
  it("lists a docked panel, opens it as the widget and clears it with the extensions", async () => {
    registerDockPanel({
      key: "ext:alpha/board",
      label: "Board",
      icon: "i-x",
      order: 1,
      button: true,
      component: { template: "<div />" },
    })
    const { wrapper, ctx } = mountDock()
    const button = wrapper.find("[data-test='v2-dock-ext:alpha/board']")
    expect(button.exists()).toBe(true)
    expect(button.attributes("title")).toBe("Board")

    await button.trigger("click")
    expect(ctx().widget.value).toBe("ext:alpha/board")

    clearDockPanels()
    await wrapper.vm.$nextTick()
    expect(wrapper.find("[data-test='v2-dock-ext:alpha/board']").exists()).toBe(false)
  })
})

describe("Dock panels without a button", () => {
  it("lists them in the More menu, by name, and opens one as the widget", async () => {
    registerDockPanel({
      key: "ext:@builtin/budget",
      label: "Budget",
      component: { template: "<div />" },
    })
    const { wrapper, ctx } = mountDock()
    expect(wrapper.find("[data-test='v2-dock-ext:@builtin/budget']").exists()).toBe(false)
    await wrapper.find("[data-test='v2-dock-more']").trigger("click")
    const row = wrapper.find("[data-test='v2-more-ext:@builtin/budget']")
    expect(row.text()).toBe("Budget")
    await row.trigger("click")
    expect(ctx().widget.value).toBe("ext:@builtin/budget")
    clearDockPanels()
  })
})

describe("Dock pill", () => {
  it("closes a widget opened while the dock is collapsed, and expands otherwise", async () => {
    localStorage.setItem("kt.v2.dock.expanded", "0")
    const { wrapper, ctx } = mountDock()
    ctx().openWidget("usage")
    await wrapper.find("[data-test='v2-dock-pill']").trigger("click")
    expect(ctx().widget.value).toBe(null)
    expect(wrapper.find("[data-test='v2-dock-pill']").exists()).toBe(true)
    await wrapper.find("[data-test='v2-dock-pill']").trigger("click")
    expect(wrapper.find("[data-test='v2-dock-pill']").exists()).toBe(false)
    expect(wrapper.find("[data-test='v2-dock-more']").exists()).toBe(true)
  })
})

describe("Dock more menu", () => {
  it("is no higher than the room above the dock", async () => {
    vi.spyOn(HTMLElement.prototype, "offsetTop", "get").mockReturnValue(160)
    const { wrapper } = mountDock()
    await wrapper.find("[data-test='v2-dock-more']").trigger("click")
    const menu = wrapper.find("[data-test='v2-dock-more-menu']").element
    expect(parseInt(menu.style.maxHeight)).toBeLessThanOrEqual(160)
    vi.restoreAllMocks()
  })

  it("floats over the widget above it instead of taking layout space", async () => {
    const { wrapper, ctx } = mountDock()
    ctx().openWidget("usage")
    await wrapper.find("[data-test='v2-dock-more']").trigger("click")
    const menu = wrapper.find("[data-test='v2-dock-more-menu']")
    expect(menu.classes()).toEqual(expect.arrayContaining(["absolute", "bottom-full"]))
    expect(wrapper.find("[data-test='v2-dock']").classes()).toContain("relative")
    expect(ctx().widget.value).toBe("usage")
  })
})
