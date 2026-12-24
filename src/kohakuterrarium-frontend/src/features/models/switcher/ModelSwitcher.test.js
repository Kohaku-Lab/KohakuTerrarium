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

function mountSwitcher() {
  return mount(ModelSwitcher, {
    props: { instanceId: "session-1" },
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

  it("shows the recommended models and the one in use, the others on request", async () => {
    __modelInventoryTest.models.value = [
      { provider: "codex", name: "older", model: "older", available: true, front: false },
      { provider: "codex", name: "current", model: "current", available: true, front: false },
      { provider: "codex", name: "best", model: "best", available: true, front: true },
    ]
    const wrapper = mountSwitcher()
    await flushPromises()
    await wrapper.find(".model-pill").trigger("click")
    await flushPromises()
    const names = () => wrapper.findAll(".model-row .truncate").map((one) => one.text())
    expect(names()).toEqual(["best", "current"])
    await wrapper.get("[data-test=model-more]").trigger("click")
    expect(new Set(names())).toEqual(new Set(["best", "older", "current"]))
    expect(wrapper.find("[data-test=model-more]").exists()).toBe(false)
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
