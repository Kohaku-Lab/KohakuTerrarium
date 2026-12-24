import { flushPromises, mount } from "@vue/test-utils"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"
import { defineComponent, h, reactive, ref } from "vue"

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
  return { __inventory: state, useModelInventory: () => state }
})
vi.mock("@/platform/device/useDensity", () => ({
  useDensity: () => ({ isCompact: { value: false } }),
}))
vi.mock("@/platform/hosts/hosts", async () => {
  const { reactive } = await import("vue")
  const hosts = reactive({ activeHostId: null })
  return { useHostsStore: () => hosts }
})
vi.mock("@/platform/i18n/locale", async (importOriginal) => ({
  ...(await importOriginal()),
  useLocaleStore: () => ({ locale: "en" }),
}))
vi.mock("@/platform/api/api", () => {
  const switchCreatureModel = vi.fn()
  return { __api: { switchCreatureModel }, terrariumAPI: { switchCreatureModel } }
})

import ComposerModelPicker from "./ComposerModelPicker.vue"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { fireModelConfigOpen } from "@/features/shell/palette/layoutEvents"
import { __inventory } from "@/features/models/inventory/useModelInventory"
import { __api } from "@/platform/api/api"

const STUBS = {
  ElDrawer: { template: '<div><slot v-if="$attrs.modelValue" /></div>' },
  ElInput: { template: "<div />" },
  ElButton: { emits: ["click"], template: "<button @click=\"$emit('click')\"><slot /></button>" },
  ElOption: true,
  ElSelect: true,
  ElIcon: { template: "<span><slot /></span>" },
  ArrowDown: true,
}

function mountPicker(chat, instance, tabKey) {
  const refresh = vi.fn()
  const Host = defineComponent({
    setup() {
      provideSessionV2(
        createSessionV2({ instance: ref(instance), instanceId: ref("g1"), chat, refresh }),
      )
      return () => h(ComposerModelPicker, { tabKey: tabKey || chat.activeTab })
    },
  })
  return { wrapper: mount(Host, { global: { stubs: STUBS } }), refresh }
}

const INSTANCE = {
  id: "g1",
  graph_id: "g1",
  creatures: [
    { name: "boss", llm_name: "codex/current", model: "current" },
    { name: "worker", llm_name: "codex/other", model: "other" },
  ],
}

const pill = (wrapper) => wrapper.find(".model-pill")

beforeEach(() => {
  setActivePinia(createPinia())
  vi.resetAllMocks()
  __inventory.models.value = [
    { provider: "codex", name: "current", model: "current", available: true },
    { provider: "codex", name: "other", model: "other", available: true },
  ]
  __inventory.ensureLoaded.mockResolvedValue(__inventory.models.value)
  __inventory.revalidateIfStale.mockResolvedValue(__inventory.models.value)
  __api.switchCreatureModel.mockResolvedValue({ model: "codex/other" })
})

describe("ComposerModelPicker", () => {
  it("shows the open conversation's model and follows tab switches", async () => {
    const chat = reactive({ activeTab: "worker", _rootSourceName: null, modelByTab: {} })
    const { wrapper } = mountPicker(chat, INSTANCE)
    await flushPromises()
    expect(pill(wrapper).text()).toContain("other")
    expect(pill(wrapper).attributes("title")).toBe("codex/other")

    chat.activeTab = "boss"
    await flushPromises()
    expect(pill(wrapper).text()).toContain("current")

    chat.modelByTab.boss = { llmName: "codex/live@reasoning=high" }
    await flushPromises()
    expect(pill(wrapper).text()).toContain("live")
    expect(pill(wrapper).text()).toContain("reasoning=high")
  })

  it("opens for the conversation that a request names, else for the active one", async () => {
    const chat = reactive({ activeTab: "boss", _rootSourceName: null, modelByTab: {} })
    const { wrapper } = mountPicker(chat, INSTANCE, "worker")
    const open = async (request) => {
      fireModelConfigOpen({ instanceId: "g1", ...request })
      await flushPromises()
      return wrapper.findAll(".model-row").length > 0
    }
    await flushPromises()
    expect(await open({})).toBe(false)
    expect(await open({ tab: "boss" })).toBe(false)
    expect(await open({ tab: "worker" })).toBe(true)
    wrapper.unmount()
  })

  it("is disabled in a channel conversation and never switches", async () => {
    const chat = reactive({ activeTab: "ch:general", _rootSourceName: null, modelByTab: {} })
    const { wrapper } = mountPicker(chat, INSTANCE)
    await flushPromises()
    expect(pill(wrapper).attributes("disabled")).toBeDefined()
    expect(wrapper.find("[data-test=v2-composer-model]").attributes("title")).toContain("channel")
  })

  it("switches the privileged node behind the root tab by its creature name", async () => {
    const chat = reactive({ activeTab: "root", _rootSourceName: "boss", modelByTab: {} })
    const { wrapper, refresh } = mountPicker(chat, INSTANCE)
    await flushPromises()
    expect(pill(wrapper).text()).toContain("current")

    await pill(wrapper).trigger("click")
    await wrapper
      .findAll(".model-row")
      .find((row) => row.text().includes("other"))
      .trigger("click")
    await wrapper
      .findAll("button")
      .find((b) => b.text().trim() === "Switch")
      .trigger("click")
    await flushPromises()

    expect(__api.switchCreatureModel).toHaveBeenCalledWith("g1", "boss", "codex/other")
    expect(chat.modelByTab.root.llmName).toBe("codex/other")
    expect(chat.modelByTab.boss.llmName).toBe("codex/other")
    expect(refresh).toHaveBeenCalledTimes(1)
    expect(pill(wrapper).text()).toContain("other")
    expect(pill(wrapper).attributes("title")).toBe("codex/other")
  })

  it("prefills the context field from the open creature's live length and window", async () => {
    const chat = reactive({
      activeTab: "worker",
      _rootSourceName: null,
      modelByTab: { worker: { llmName: "codex/other", maxContext: 300000, contextWindow: 400000 } },
    })
    const instance = {
      ...INSTANCE,
      creatures: INSTANCE.creatures.map((c) =>
        c.name === "boss" ? { ...c, max_context: 128000, context_window: 200000 } : c,
      ),
    }
    const { wrapper } = mountPicker(chat, instance)
    await flushPromises()
    await pill(wrapper).trigger("click")
    await flushPromises()
    const field = () => wrapper.find("[data-test='model-context-input']")
    expect(field().attributes("model-value")).toBe("300k")
    expect(wrapper.find("[data-test='model-context-note']").text()).toContain("Model window: 400k")

    chat.activeTab = "boss"
    await flushPromises()
    await pill(wrapper).trigger("click")
    await pill(wrapper).trigger("click")
    await flushPromises()
    expect(field().attributes("model-value")).toBe("128k")
    expect(wrapper.find("[data-test='model-context-note']").text()).toContain("Model window: 200k")
  })
})
