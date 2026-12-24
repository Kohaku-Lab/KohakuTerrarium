import { createPinia, setActivePinia } from "pinia"
import { flushPromises, mount } from "@vue/test-utils"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/features/models/inventory/useModelInventory", async () => {
  const { ref } = await import("vue")
  const state = {
    models: ref([]),
    initialLoading: ref(false),
    refreshing: ref(false),
    ensureLoaded: vi.fn(),
    revalidateIfStale: vi.fn(),
    refresh: vi.fn(),
  }
  return {
    __modelInventoryTest: state,
    useModelInventory: () => state,
  }
})

vi.mock("@/features/models/switcher/instanceContext", async () => {
  const { ref } = await import("vue")
  const currentInstance = ref(null)
  return {
    __instanceContextTest: { currentInstance },
    useInstanceContext: () => ({ instance: currentInstance }),
  }
})

vi.mock("@/platform/device/useDensity", () => ({
  useDensity: () => ({ isCompact: { value: false } }),
}))

vi.mock("@/features/chat/store/chat", () => {
  const chat = {
    tabs: ["agent"],
    terrariumTarget: "agent",
    modelByTab: {},
    sessionInfo: { llmName: "codex/current", model: "codex/current" },
    setActiveTab: vi.fn(),
    openTab: vi.fn(),
  }
  return { __chatTest: chat, useChatStore: () => chat }
})

vi.mock("@/platform/hosts/hosts", async () => {
  const { reactive } = await import("vue")
  const hosts = reactive({ activeHostId: null })
  return { __hostsTest: hosts, useHostsStore: () => hosts }
})

vi.mock("@/features/shell/store/instances", () => {
  const instances = { current: null, list: [], fetchOne: vi.fn() }
  return { __instancesTest: instances, useInstancesStore: () => instances }
})

vi.mock("@/platform/api/api", () => {
  const switchCreatureModel = vi.fn()
  return {
    __apiTest: { switchCreatureModel },
    terrariumAPI: { switchCreatureModel },
  }
})

vi.mock("@/features/shell/palette/layoutEvents", () => ({
  LAYOUT_EVENTS: { MODEL_CONFIG_OPEN: "model:config-open" },
  onLayoutEvent: () => () => {},
}))
vi.mock("vue-router", () => ({ useRoute: () => ({ params: {}, query: {} }) }))

import ModelSwitcher from "./ModelSwitcher.vue"
import { __instanceContextTest } from "@/features/models/switcher/instanceContext"
import { __modelInventoryTest } from "@/features/models/inventory/useModelInventory"
import { __chatTest } from "@/features/chat/store/chat"
import { __hostsTest } from "@/platform/hosts/hosts"
import { __instancesTest } from "@/features/shell/store/instances"
import { __apiTest } from "@/platform/api/api"

function deferred() {
  let resolve
  const promise = new Promise((resolvePromise) => {
    resolve = resolvePromise
  })
  return { promise, resolve }
}

function mountSwitcher(stubs = {}, attachTo) {
  return mount(ModelSwitcher, {
    props: { instanceId: "session-1" },
    attachTo,
    global: {
      stubs: {
        ElDrawer: { template: '<div><slot v-if="$attrs.modelValue" /></div>' },
        ElInput: { template: "<div />" },
        ElButton: {
          emits: ["click"],
          template: "<button @click=\"$emit('click')\"><slot /></button>",
        },
        ElOption: true,
        ElSelect: true,
        ElIcon: { template: "<span><slot /></span>" },
        ArrowDown: true,
        ...stubs,
      },
    },
  })
}

function buttonByText(wrapper, text) {
  return wrapper.findAll("button").find((button) => button.text().trim() === text)
}

beforeEach(() => {
  vi.stubGlobal("useRoute", () => ({ params: {}, query: {} }))
  setActivePinia(createPinia())
  __modelInventoryTest.models.value = [
    { provider: "codex", name: "current", model: "current", available: true },
    { provider: "codex", name: "other", model: "other", available: true },
  ]
  __instanceContextTest.currentInstance.value = {
    id: "session-1",
    graph_id: "session-1",
    type: "creature",
    creatures: [{ name: "agent", llm_name: "codex/current", model: "current" }],
  }
  __chatTest.modelByTab = {}
  __chatTest.sessionInfo = { llmName: "codex/current", model: "codex/current" }
  __hostsTest.activeHostId = null
  vi.resetAllMocks()
  __modelInventoryTest.ensureLoaded.mockResolvedValue(__modelInventoryTest.models.value)
  __modelInventoryTest.revalidateIfStale.mockResolvedValue(__modelInventoryTest.models.value)
  __modelInventoryTest.refresh.mockResolvedValue(__modelInventoryTest.models.value)
  __instancesTest.fetchOne.mockResolvedValue(__instanceContextTest.currentInstance.value)
  __apiTest.switchCreatureModel.mockResolvedValue({ model: "codex/other" })
})

describe("ModelSwitcher inventory refresh", () => {
  it("preserves an in-progress valid selection when background revalidation finishes", async () => {
    const request = deferred()
    __modelInventoryTest.revalidateIfStale.mockReturnValueOnce(request.promise)
    const wrapper = mountSwitcher()
    await flushPromises()

    await wrapper.find(".model-pill").trigger("click")
    await flushPromises()
    expect(wrapper.text()).toContain("other")
    await wrapper
      .findAll(".model-row")
      .find((button) => button.text().includes("other"))
      .trigger("click")
    request.resolve(__modelInventoryTest.models.value)
    await flushPromises()
    await buttonByText(wrapper, "Switch").trigger("click")
    await flushPromises()

    expect(__apiTest.switchCreatureModel).toHaveBeenCalledWith("session-1", "agent", "codex/other")
  })

  it("finds a model of another provider and takes it, by keyboard alone", async () => {
    __modelInventoryTest.models.value.push(
      { provider: "local", name: "alpha", model: "alpha", available: true },
      { provider: "local", name: "beta", model: "beta", available: true },
      { provider: "local", name: "gamma", model: "gamma", available: true },
    )
    const wrapper = mountSwitcher({ ElInput: false }, document.body)
    await flushPromises()
    await wrapper.find(".model-pill").trigger("click")
    await flushPromises()
    const press = (key) =>
      document.activeElement.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true }))
    const rows = () => wrapper.findAll(".model-row")
    const search = wrapper.find("input")

    await search.setValue("local")
    await flushPromises()
    expect(rows()).toHaveLength(3)
    expect(rows().filter((row) => row.attributes("tabindex") === "0")).toHaveLength(1)

    search.element.focus()
    press("ArrowDown")
    press("End")
    expect(document.activeElement).toBe(rows()[2].element)
    press("Home")
    press("ArrowUp")
    expect(document.activeElement).toBe(search.element)
    press("ArrowDown")
    press("ArrowDown")
    await rows()[1].trigger("click")
    const taken = rows()[1].text()
    press("Enter")
    await flushPromises()
    expect(__apiTest.switchCreatureModel).toHaveBeenCalledWith(
      "session-1",
      "agent",
      expect.stringMatching(/^local\/\w+$/),
    )
    expect(taken).toContain(__apiTest.switchCreatureModel.mock.calls[0][2].split("/")[1])
    wrapper.unmount()
  })

  it("closes the open drawer when the active host changes", async () => {
    const wrapper = mountSwitcher()
    await flushPromises()

    await wrapper.find(".model-pill").trigger("click")
    await flushPromises()
    expect(wrapper.text()).toContain("Refresh")
    __hostsTest.activeHostId = "host-a"
    await flushPromises()

    expect(wrapper.text()).not.toContain("Refresh")
  })

  it("falls back to the current model when explicit refresh removes the draft selection", async () => {
    __modelInventoryTest.refresh.mockImplementationOnce(async () => {
      __modelInventoryTest.models.value = [
        { provider: "codex", name: "current", model: "current", available: true },
      ]
      return __modelInventoryTest.models.value
    })
    const wrapper = mountSwitcher()
    await flushPromises()

    await wrapper.find(".model-pill").trigger("click")
    await flushPromises()
    expect(wrapper.text()).toContain("other")
    await wrapper
      .findAll(".model-row")
      .find((button) => button.text().includes("other"))
      .trigger("click")
    await buttonByText(wrapper, "Refresh").trigger("click")
    await flushPromises()

    expect(buttonByText(wrapper, "Switch").attributes("disabled")).toBeDefined()
  })

  it("prefills the context field from the tracked creature and switches with context=<n>", async () => {
    __chatTest.modelByTab = {
      agent: { llmName: "codex/current", maxContext: 300000, contextWindow: 400000 },
    }
    const wrapper = mountSwitcher()
    await flushPromises()
    await wrapper.find(".model-pill").trigger("click")
    await flushPromises()

    const field = wrapper.find("[data-test='model-context-input']")
    expect(field.attributes("model-value")).toBe("300k")
    expect(wrapper.find("[data-test='model-context-note']").text()).toContain("Model window: 400k")
    await wrapper.find("[data-context-pick='1000000']").trigger("click")
    expect(wrapper.find("[data-test='model-context-warning']").text()).toContain("400k")
    await buttonByText(wrapper, "Switch").trigger("click")
    await flushPromises()

    expect(__apiTest.switchCreatureModel).toHaveBeenCalledWith(
      "session-1",
      "agent",
      "codex/current@context=1000000",
    )
  })
})
