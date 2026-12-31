import { DOMWrapper, flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/features/models/inventory/useModelInventory", async () => {
  const { ref } = await import("vue")
  const state = {
    models: ref([]),
    initialLoading: ref(false),
    refreshing: ref(false),
    ensureLoaded: vi.fn(async () => {}),
    revalidateIfStale: vi.fn(async () => {}),
    refresh: vi.fn(async () => {}),
  }
  return { __inventory: state, useModelInventory: () => state }
})
vi.mock("@/platform/api/api", () => ({
  terrariumAPI: { switchCreatureModel: vi.fn(), getAsking: vi.fn(), setAsking: vi.fn() },
  settingsAPI: {
    getUIPrefs: vi.fn(),
    updateUIPrefs: vi.fn().mockResolvedValue({ values: {} }),
    getDefaultModel: vi.fn(async () => ({ default_model: "" })),
    setDefaultModel: vi.fn(async (name) => ({ default_model: name })),
  },
}))
vi.mock("element-plus", () => ({ ElMessage: { success: vi.fn(), error: vi.fn() } }))
vi.mock("@/platform/navigation/useOpeningTap", () => ({ useOpeningTap: () => () => {} }))

import ModelSheet from "./ModelSheet.vue"
import { rememberModels } from "./recentModels"
import { mountInSession, PHONE_INSTANCE } from "@/features/session/testing/phoneHost"
import { __inventory } from "@/features/models/inventory/useModelInventory"
import { activeSection, askedAnchor } from "@/state/settings/settingsNav"
import { useTabsStore } from "@/state/tabs/tabs"
import { settingsAPI, terrariumAPI } from "@/platform/api/api"
import { _resetUIPrefsForTests } from "@/platform/prefs/uiPrefs"

const MODELS = [
  {
    provider: "codex",
    name: "gpt-6",
    model: "gpt-6",
    available: true,
    is_default: true,
    variation_groups: { reasoning: { low: {}, high: {} } },
  },
  {
    provider: "codex",
    name: "gpt-5",
    model: "gpt-5",
    available: true,
    max_context: 272000,
    context_window: 400000,
  },
  { provider: "openai", name: "mini", model: "gpt-mini", available: false },
]

const switched = terrariumAPI.switchCreatureModel
const $ = (w, id) => w.find(`[data-test='${id}']`)
const ids = (w, prefix) =>
  w.findAll(`[data-test^='${prefix}']`).map((b) => b.attributes("data-test").slice(prefix.length))

let mounted = null
async function open(initialAgent, options = {}) {
  mounted?.wrapper.unmount()
  const stubs = { teleport: false }
  mounted = mountInSession(ModelSheet, { props: { initialAgent }, stubs, ...options })
  mounted.ctx.openSheet("model", { agent: initialAgent })
  await flushPromises()
  return { ...mounted, wrapper: new DOMWrapper(document.body) }
}
const workerOn = (llm_name, extra = {}) => ({
  ...PHONE_INSTANCE,
  creatures: PHONE_INSTANCE.creatures.map((c) =>
    c.name === "worker" ? { ...c, llm_name, ...extra } : c,
  ),
})

beforeEach(() => {
  localStorage.clear()
  _resetUIPrefsForTests()
  setActivePinia(createPinia())
  vi.clearAllMocks()
  switched.mockImplementation(async (_sid, _name, model) => ({ model }))
  __inventory.models.value = MODELS
  terrariumAPI.getAsking.mockResolvedValue({ asks: null, whose: "", settings: true })
})

afterEach(() => {
  mounted?.wrapper.unmount()
  mounted = null
})

describe("the phone's model sheet", () => {
  it("switches with one tap, records it under both chat keys and closes", async () => {
    const { wrapper, ctx, chat } = await open("lead")
    expect(wrapper.text()).toContain("Model of lead")
    expect($(wrapper, "model-gpt-6").attributes("aria-current")).toBe("true")
    await $(wrapper, "model-gpt-6").trigger("click")
    expect(switched).not.toHaveBeenCalled()

    await $(wrapper, "model-provider-openai").trigger("click")
    expect($(wrapper, "model-mini").text()).toContain("no key or login yet")
    await $(wrapper, "model-mini").trigger("click")
    await flushPromises()
    expect(switched).toHaveBeenCalledWith("g1", "lead", "openai/mini")
    expect([chat.modelByTab.root.llmName, chat.modelByTab.lead.llmName]).toEqual([
      "openai/mini",
      "openai/mini",
    ])
    expect(ctx.sheet.value).toBe(null)
  })

  it("shows the recommended models and the others on a tap", async () => {
    const older = { provider: "codex", name: "gpt-4", model: "gpt-4", available: true }
    __inventory.models.value = [...MODELS, { ...older, front: false }]
    const { wrapper } = await open("lead")
    expect($(wrapper, "model-gpt-4").exists()).toBe(false)
    await $(wrapper, "model-more").trigger("click")
    expect($(wrapper, "model-gpt-4").exists()).toBe(true)
    expect($(wrapper, "model-more").exists()).toBe(false)
  })

  it("tells a preset without its provider from one without a key", async () => {
    const gone = { provider: "acme", name: "fast", model: "m1", provider_missing: true }
    __inventory.models.value = [...MODELS, { ...gone, available: false }]
    const { wrapper } = await open("lead")
    await $(wrapper, "model-provider-acme").trigger("click")
    expect($(wrapper, "model-fast").text()).toContain("Provider missing")
    expect($(wrapper, "model-fast").text()).not.toContain("no key")
  })

  it("leads to the providers when the model tapped has no key", async () => {
    switched.mockRejectedValue({ response: { data: { detail: "run kt login openai" } } })
    const { wrapper } = await open("worker")
    await $(wrapper, "model-provider-openai").trigger("click")
    await $(wrapper, "model-mini").trigger("click")
    await flushPromises()
    expect($(wrapper, "model-no-key").text()).toContain("mini")
    expect($(wrapper, "model-error").exists()).toBe(false)
    await $(wrapper, "model-connect").trigger("click")
    expect(useTabsStore().activeId).toBe("settings")
    expect(activeSection.value).toBe("providers")
  })

  it("offers the models used lately with their variations, then the other creatures'", async () => {
    rememberModels(["openai/mini", "codex/gpt-6@reasoning=low", "gone/model"])
    const { wrapper } = await open("worker")
    expect(ids(wrapper, "model-recent-")).toEqual(["mini", "gpt-6"])
    expect($(wrapper, "model-recent-gpt-6").text()).toContain("ChatGPT · Reasoning low")
    await $(wrapper, "model-recent-gpt-6").trigger("click")
    await flushPromises()
    expect(switched).toHaveBeenCalledWith("g1", "worker", "codex/gpt-6@reasoning=low")

    localStorage.clear()
    _resetUIPrefsForTests()
    const fresh = await open("worker")
    expect($(fresh.wrapper, "model-recent-gpt-6").text()).toContain("Reasoning high")
  })

  it("changes a variation of the model in use and stays open", async () => {
    const { wrapper, ctx } = await open("lead")
    expect($(wrapper, "model-var-reasoning-high").attributes("aria-pressed")).toBe("true")
    await $(wrapper, "model-var-reasoning-low").trigger("click")
    await flushPromises()
    expect(switched).toHaveBeenLastCalledWith("g1", "lead", "codex/gpt-6@reasoning=low")
    expect($(wrapper, "model-var-reasoning-low").attributes("aria-pressed")).toBe("true")
    await $(wrapper, "model-var-reasoning-low").trigger("click")
    await flushPromises()
    expect(switched).toHaveBeenLastCalledWith("g1", "lead", "codex/gpt-6")
    expect(ctx.sheet.value.kind).toBe("model")
  })

  it("sets a context length, warns above the window, and takes it away again", async () => {
    const instance = workerOn("codex/gpt-5", { max_context: 300000, context_window: 400000 })
    const { wrapper } = await open("worker", { instance })
    expect($(wrapper, "model-context-row").text()).toContain("300k")
    await $(wrapper, "model-context-row").trigger("click")
    const set = () => $(wrapper, "model-context-set")
    const input = $(wrapper, "model-context-input")
    expect(input.element.value).toBe("300k")
    expect(set().attributes("disabled")).toBeDefined()
    await input.setValue("lots")
    expect(wrapper.find("[role='alert']").exists()).toBe(true)
    expect(set().attributes("disabled")).toBeDefined()
    await input.setValue("500k")
    expect($(wrapper, "model-context-over").text()).toContain("400k")
    await $(wrapper, "model-context").trigger("submit")
    await flushPromises()
    expect(switched).toHaveBeenLastCalledWith("g1", "worker", "codex/gpt-5@context=500000")
    expect(input.element.value).toBe("500k")
    await input.setValue("")
    await $(wrapper, "model-context").trigger("submit")
    await flushPromises()
    expect(switched).toHaveBeenLastCalledWith("g1", "worker", "codex/gpt-5")
  })

  it("shows the length a conversation is kept to, not what its model holds", async () => {
    const sizes = { max_context: 400000, context_window: 400000 }
    const kept = { ...sizes, context_limit: 200000, context_length: 200000 }
    const { wrapper } = await open("worker", { instance: workerOn("codex/gpt-5", kept) })
    expect($(wrapper, "model-context-row").text()).toContain("200k")
    await $(wrapper, "model-context-row").trigger("click")
    expect($(wrapper, "model-context-200000").attributes("aria-pressed")).toBe("true")
    expect($(wrapper, "model-context").text()).toContain("with any model")
  })

  it("keeps the context length when a variation changes", async () => {
    const instance = workerOn("codex/gpt-6@reasoning=high,context=200000")
    const { wrapper } = await open("worker", { instance })
    await $(wrapper, "model-var-reasoning-low").trigger("click")
    expect(switched).toHaveBeenCalledWith(
      "g1",
      "worker",
      "codex/gpt-6@reasoning=low,context=200000",
    )
  })

  it("ticks what new creatures start with, saves it for them and gives it back", async () => {
    const start = async (now, llm_name) => {
      settingsAPI.getDefaultModel.mockResolvedValue({ default_model: now })
      const { wrapper } = await open("worker", { instance: workerOn(llm_name) })
      const row = () => $(wrapper, "model-for-new")
      const press = async () => {
        await row().trigger("click")
        await flushPromises()
        return row().attributes("aria-checked")
      }
      return { wrapper, press, ticked: () => row().attributes("aria-checked") }
    }
    const saved = () => settingsAPI.setDefaultModel.mock.calls.map(([name]) => name)
    const used = "codex/gpt-6@reasoning=high,context=200000"

    const one = await start("codex/gpt-5", used)
    expect(one.ticked()).toBe("false")
    expect(await one.press()).toBe("true")
    expect(await one.press()).toBe("false")
    expect(saved()).toEqual([used, "codex/gpt-5"])
    settingsAPI.setDefaultModel.mockRejectedValueOnce(new Error("disk full"))
    expect(await one.press()).toBe("false")
    expect($(one.wrapper, "model-for-new-error").text()).toContain("disk full")
    // Another option of the model in use is another choice.
    expect(await one.press()).toBe("true")
    await $(one.wrapper, "model-var-reasoning-low").trigger("click")
    await flushPromises()
    expect(one.ticked()).toBe("false")

    // It was so already, however it is written: the row says so and changes nothing.
    settingsAPI.setDefaultModel.mockClear()
    const two = await start("codex/gpt-6@context=200k,reasoning=high", used)
    expect(two.ticked()).toBe("true")
    expect(await two.press()).toBe("true")
    expect($(two.wrapper, "model-for-new-stays").text()).toContain("gpt-6")
    expect(saved()).toEqual([])
  })

  it("has the creature go ahead, and says whose choice holds", async () => {
    expect($((await open("lead")).wrapper, "model-asking").exists()).toBe(false)
    terrariumAPI.getAsking.mockResolvedValue({ asks: true, whose: "settings", settings: true })
    const { wrapper, ctx } = await open("lead")
    await $(wrapper, "asking-now").trigger("click")
    const pressed = (id) => $(wrapper, `asking-${id}`).attributes("aria-pressed")
    expect([pressed("ask"), pressed("free"), pressed("settings")]).toEqual([
      "false",
      "false",
      "true",
    ])
    terrariumAPI.setAsking.mockResolvedValue({ asks: false, whose: "here", settings: true })
    await $(wrapper, "asking-free").trigger("click")
    await flushPromises()
    expect(terrariumAPI.setAsking.mock.calls[0].slice(1)).toEqual(["lead", "free"])
    expect([pressed("free"), pressed("settings")]).toEqual(["true", "false"])
    terrariumAPI.setAsking.mockRejectedValue(new Error("no way"))
    await $(wrapper, "asking-ask").trigger("click")
    await flushPromises()
    expect($(wrapper, "asking-error").text()).toContain("no way")
    expect(pressed("free")).toBe("true")
    await $(wrapper, "asking-open-settings").trigger("click")
    expect([activeSection.value, askedAnchor.value]).toEqual(["runtime", "approvals"])
    expect(ctx.sheet.value).toBeNull()
  })

  it("searches all providers at once", async () => {
    const { wrapper } = await open("lead")
    await $(wrapper, "model-search").setValue("mini")
    expect($(wrapper, "model-current").exists()).toBe(false)
    expect($(wrapper, "model-mini").text()).toContain("OpenAI")
    expect($(wrapper, "model-gpt-6").exists()).toBe(false)
    await $(wrapper, "model-search").setValue("nothing like it")
    expect(wrapper.text()).toContain("No model by that name.")
  })

  it("stays open with the reason when the switch fails", async () => {
    switched.mockRejectedValue({ response: { data: { detail: "no such model" } } })
    const { wrapper, ctx } = await open("worker")
    await $(wrapper, "model-gpt-6").trigger("click")
    await flushPromises()
    expect($(wrapper, "model-error").text()).toContain("no such model")
    expect(ctx.sheet.value.kind).toBe("model")
    expect($(wrapper, "model-gpt-6").attributes("disabled")).toBeUndefined()
  })

  it("offers only what the creature's class may run", async () => {
    const ext = { backend_type: "ext", exclusive_to: "pkg.mod:Ext" }
    __inventory.models.value = [
      ...MODELS.map((m) => ({ ...m, backend_type: m.provider, exclusive_to: null })),
      { provider: "ext", name: "e-1", model: "e-1", available: true, ...ext },
    ]
    const as = (locked_backend) =>
      workerOn("ext/e-1", { creature_class: ext.exclusive_to, locked_backend })
    const providers = async (instance) =>
      ids((await open("worker", { instance })).wrapper, "model-provider-")
    expect(await providers(PHONE_INSTANCE)).toEqual(["codex", "openai"])
    expect(await providers(as("ext"))).toEqual(["ext"])
    expect(await providers(as(null))).toEqual(["codex", "ext", "openai"])
  })

  it("says at a provider that its package is behind", async () => {
    const newer = { installed: "0.3.2", version: "0.4.8", linked: false }
    const backends = [{ name: "codex", package: "kt-codex", newer }, { name: "openai" }]
    __inventory.catalog = { getBackends: async () => ({ backends }) }
    try {
      const { wrapper } = await open("worker")
      expect($(wrapper, "older-package").text()).toContain("0.4.8")
      await $(wrapper, "model-provider-openai").trigger("click")
      expect($(wrapper, "older-package").exists()).toBe(false)
    } finally {
      delete __inventory.catalog
    }
  })
})
