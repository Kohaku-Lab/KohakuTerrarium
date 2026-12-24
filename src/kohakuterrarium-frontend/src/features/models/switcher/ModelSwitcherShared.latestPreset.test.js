import { flushPromises, mount } from "@vue/test-utils"
import { computed, ref } from "vue"
import { describe, expect, it, vi } from "vitest"

import {
  createModelInventory,
  ModelSwitcher,
  MODEL_SWITCHER_CONTEXT,
} from "@kohakuterrarium/chat-ui"

// Provider-models rows can carry `latest_preset`: the single saved preset bound
// to the row, refreshed with the provider's current facts. The panel should
// draft from the latest data, offer "Update & switch", upsert the saved preset
// by name, and switch with the saved-name selector.
const savedPreset = {
  provider: "deepseek",
  name: "deepseek-flash",
  model: "deepseek-flash",
  source: "user",
  max_context: 65536,
  variation_groups: { effort: { high: {} } },
}
const latestPreset = {
  ...savedPreset,
  max_context: 131072,
  context_window: 131072,
  variation_groups: { effort: { high: {}, low: {} }, speed: { fast: {} } },
}

// Each test gets a fresh host key: the model inventory keeps buckets per host
// at module level, so a shared key would leak models across mounts.
let hostKeySeq = 0

function makeContext(overrides = {}) {
  const instance = ref({
    id: "session-1",
    graph_id: "session-1",
    type: "terrarium",
    has_root: true,
    creatures: [{ name: "root", is_root: true }, { name: "beta" }],
  })
  const inventory = createModelInventory({
    getHostKey: () => overrides.hostKey || `latest-host-${++hostKeySeq}`,
    // The saved inventory holds the row's bound preset as a user model.
    fetchModels: async () => overrides.models || [savedPreset],
  })
  return {
    instance,
    isTerrarium: computed(() => instance.value?.type === "terrarium"),
    targetOptions: ref([
      { value: "root", label: "root" },
      { value: "beta", label: "beta" },
    ]),
    selectedTarget: ref("beta"),
    currentModel: ref(overrides.currentModel || "deepseek/deepseek-flash"),
    // The live session's (outdated) context facts, as a host would report them.
    currentMaxContext: computed(() => overrides.currentMaxContext ?? 131072),
    currentContextWindow: computed(() => overrides.currentContextWindow ?? null),
    selectTarget: vi.fn(),
    switchModel: overrides.switchModel || vi.fn(async () => "deepseek/deepseek-flash"),
    inventory,
    onHostChange: vi.fn(() => () => {}),
    onOpenRequest: vi.fn(() => () => {}),
  }
}

function mountShared(context) {
  return mount(ModelSwitcher, {
    global: {
      provide: { [MODEL_SWITCHER_CONTEXT]: context },
      stubs: {
        ElDrawer: { template: '<div><slot v-if="$attrs.modelValue" /></div>' },
        ElInput: true,
        ElButton: {
          emits: ["click"],
          template: "<button @click=\"$emit('click')\"><slot /></button>",
        },
        ElOption: true,
        ElSelect: { name: "ElSelect", props: ["modelValue"], template: "<div><slot /></div>" },
        ElIcon: { template: "<span><slot /></span>" },
        ArrowDown: true,
      },
    },
  })
}

function buttonByText(wrapper, text) {
  return wrapper.findAll("button").find((button) => button.text().trim() === text)
}

async function openDrawer(wrapper) {
  await wrapper.find(".model-pill").trigger("click")
  await flushPromises()
  // The saved inventory holds user presets, so the drawer opens on the saved
  // tab; the provider-models tab is where catalog rows live.
  const providerTab = buttonByText(wrapper, "Provider models")
  if (providerTab) {
    await providerTab.trigger("click")
    await flushPromises()
  }
}

function catalogApi(row) {
  return {
    getBackends: vi.fn(async () => ({
      backends: [{ name: "deepseek", available: true, model_discovery: true }],
    })),
    discoverModels: vi.fn(async () => ({ models: [row] })),
    saveProfile: vi.fn(async () => ({})),
  }
}

const rowWithLatest = {
  id: "deepseek-flash",
  name: "DeepSeek-V4.1-Flash",
  has_preset: true,
  preset: savedPreset,
  latest_preset: latestPreset,
  max_context: 65536,
  context_window: 65536,
}

const rowPlain = {
  id: "deepseek-flash",
  name: "DeepSeek-V4.1-Flash",
  has_preset: true,
  preset: savedPreset,
  max_context: 65536,
  context_window: 65536,
}

describe("ModelSwitcherShared latest_preset", () => {
  it("drafts the latest default context for the current model's row, not the live value", async () => {
    // The current model is the outdated saved preset (live session context
    // 131072), but the row carries latest_preset with max_context 1050000:
    // the field shows the latest default, unpinned, selector without context=.
    const latest = { ...latestPreset, max_context: 1050000, context_window: 1050000 }
    const row = {
      ...rowWithLatest,
      latest_preset: latest,
      max_context: 1050000,
      context_window: 1050000,
    }
    const context = makeContext({ currentMaxContext: 131072 })
    const api = catalogApi(row)
    context.inventory.catalog = api
    const wrapper = mountShared(context)
    await openDrawer(wrapper)
    await wrapper.get('[aria-label="Provider models"] .model-row').trigger("click")
    // The field prefills the latest default (1.05M), not the live 131072,
    // and the note/suggestions follow the latest window.
    expect(wrapper.get('[data-test="model-context"]').text()).toContain("1.05M (model)")
    expect(wrapper.get('[data-test="model-context"]').text()).toContain("Model window: 1.05M")
    expect(wrapper.get('[data-test="model-context"]').text()).not.toContain("131072")
    expect(wrapper.get('[data-test="model-context"]').text()).not.toContain("131.1k")
    // Unpinned: the selector carries no context= and switching would not send one.
    expect(wrapper.get("code").text()).toBe("deepseek/deepseek-flash")
    expect(context.switchModel).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it("drafts the variations from latest_preset and offers Update & switch", async () => {
    const context = makeContext()
    const api = catalogApi(rowWithLatest)
    context.inventory.catalog = api
    const wrapper = mountShared(context)
    await openDrawer(wrapper)
    await wrapper.get('[aria-label="Provider models"] .model-row').trigger("click")
    // The variations panel lists the latest groups and options.
    const chips = wrapper.findAll(".model-switcher-variations .variation-chip")
    expect(chips.map((c) => c.text()).join("|")).toContain("low")
    expect(chips.map((c) => c.text()).join("|")).toContain("fast")
    const titles = wrapper.findAll(".variation-group-title").map((t) => t.text())
    expect(titles).toEqual(["effort", "speed"])
    // The context suggestions follow the latest window.
    expect(wrapper.get('[data-test="model-context"]').text()).toContain("131.1k (model)")
    expect(buttonByText(wrapper, "Update & switch")).toBeTruthy()
    expect(buttonByText(wrapper, "Save & switch")).toBeFalsy()
    wrapper.unmount()
  })

  it("upserts the latest payload without create_only and switches by saved name", async () => {
    const context = makeContext()
    const api = catalogApi(rowWithLatest)
    context.inventory.catalog = api
    const wrapper = mountShared(context)
    await openDrawer(wrapper)
    await wrapper.get('[aria-label="Provider models"] .model-row').trigger("click")
    // Pick a variation only present in the latest groups.
    const lowOption = wrapper
      .findAll(".model-switcher-variations .variation-chip")
      .find((c) => c.text().trim() === "low")
    if (!lowOption) throw new Error("variation chip for 'low' not found")
    await lowOption.trigger("click")
    await buttonByText(wrapper, "Update & switch").trigger("click")
    await flushPromises()
    expect(api.saveProfile).toHaveBeenCalledExactlyOnceWith({ ...latestPreset })
    const call = api.saveProfile.mock.calls[0][0]
    expect(call.create_only).toBeUndefined()
    expect(call.catalog_model_id).toBeUndefined()
    // The reload after the upsert is a plain (non-forced) load: on a fresh
    // entry it issues no new request, and the backend would serve its memory
    // snapshot against the updated preset (saveProfile invalidates the real
    // cache; this mock catalog only records the non-forced shape).
    expect(api.discoverModels).toHaveBeenCalledTimes(1)
    // The switch uses the saved name with the chosen latest variation.
    expect(context.switchModel).toHaveBeenCalledExactlyOnceWith({
      target: "beta",
      selector: "deepseek/deepseek-flash@effort=low",
    })
    wrapper.unmount()
  })

  it("enables Update & switch for the current model and still switches", async () => {
    // The outdated preset is the model in use (currentModel defaults to this
    // row's selector): the button must stay clickable and the switch must
    // still run so the session picks up the updated preset values.
    const context = makeContext()
    const api = catalogApi(rowWithLatest)
    context.inventory.catalog = api
    const wrapper = mountShared(context)
    await openDrawer(wrapper)
    await wrapper.get('[aria-label="Provider models"] .model-row').trigger("click")
    const button = buttonByText(wrapper, "Update & switch")
    expect(button).toBeTruthy()
    expect(button.attributes("disabled")).toBeUndefined()
    await button.trigger("click")
    await flushPromises()
    expect(api.saveProfile).toHaveBeenCalledExactlyOnceWith({ ...latestPreset })
    expect(context.switchModel).toHaveBeenCalledExactlyOnceWith({
      target: "beta",
      selector: "deepseek/deepseek-flash",
    })
    wrapper.unmount()
  })

  it("reconciles the draft when latest groups drop the chosen option", async () => {
    // Catalog refreshes after the update; the new rows no longer carry
    // latest_preset, so the draft's latest-only pick is reconciled away.
    let current = rowWithLatest
    const api = {
      getBackends: async () => ({
        backends: [{ name: "deepseek", available: true, model_discovery: true }],
      }),
      discoverModels: vi.fn(async () => ({ models: [current] })),
      saveProfile: vi.fn(async () => {
        current = rowPlain
      }),
    }
    const context = makeContext()
    context.inventory.catalog = api
    const wrapper = mountShared(context)
    await openDrawer(wrapper)
    await wrapper.get('[aria-label="Provider models"] .model-row').trigger("click")
    const lowOption = wrapper
      .findAll(".model-switcher-variations .variation-chip")
      .find((c) => c.text().trim() === "low")
    if (!lowOption) throw new Error("variation chip for 'low' not found")
    await lowOption.trigger("click")
    const reactiveDraft = wrapper.vm.$.setupState.draftSelections
    expect(reactiveDraft.effort).toBe("low")
    // The refresh replaces the row with the plain preset (no low, no speed).
    await buttonByText(wrapper, "Update & switch").trigger("click")
    await flushPromises()
    expect(reactiveDraft.effort).toBeUndefined()
    expect(reactiveDraft.speed).toBeUndefined()
    wrapper.unmount()
  })

  it("keeps Save & switch for new rows and Switch without latest_preset", async () => {
    const context = makeContext({
      currentModel: "deepseek/other",
      models: [
        { provider: "deepseek", name: "other", model: "other", available: true, source: "user" },
      ],
    })
    const api = catalogApi({ ...rowPlain, has_preset: false, preset: savedPreset })
    context.inventory.catalog = api
    const wrapper = mountShared(context)
    await openDrawer(wrapper)
    await wrapper.get('[aria-label="Provider models"] .model-row').trigger("click")
    expect(buttonByText(wrapper, "Save & switch")).toBeTruthy()
    await buttonByText(wrapper, "Save & switch").trigger("click")
    await flushPromises()
    expect(api.saveProfile).toHaveBeenCalledWith({
      ...savedPreset,
      create_only: true,
      catalog_model_id: savedPreset.model,
    })
    expect(context.switchModel).toHaveBeenCalledExactlyOnceWith({
      target: "beta",
      selector: "deepseek/deepseek-flash",
    })
    wrapper.unmount()
  })
})

it("shows the recommended models and the one in use, the others on request", async () => {
  const model = (name, front) => ({ provider: "acme", name, model: name, available: true, front })
  const context = makeContext({
    models: [model("older", false), model("current", false), model("best", true)],
    currentModel: "acme/current",
  })
  const wrapper = mountShared(context)
  await flushPromises()
  await wrapper.find(".model-pill").trigger("click")
  await flushPromises()
  const names = () => wrapper.findAll(".model-row .truncate").map((one) => one.text())
  expect(new Set(names())).toEqual(new Set(["best", "current"]))
  await wrapper.get("[data-test=model-more]").trigger("click")
  expect(new Set(names())).toEqual(new Set(["best", "older", "current"]))
  expect(wrapper.find("[data-test=model-more]").exists()).toBe(false)
})
