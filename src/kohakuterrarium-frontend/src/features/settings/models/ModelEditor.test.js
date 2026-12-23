import { mount } from "@vue/test-utils"
import { describe, expect, it, vi } from "vitest"
import ElementPlus from "element-plus"

vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({
    t: (key, params) =>
      params?.name ? `${key}:${params.name}` : params?.size ? `${key}:${params.size}` : key,
  }),
}))

import ModelEditor from "./ModelEditor.vue"
import { cloneOf } from "./presetModel"

const BUILTIN = {
  name: "claude-opus-4.8",
  model: "claude-opus-4-8",
  provider: "anthropic",
  source: "preset",
  is_default: false,
}
const USER = {
  name: "fast",
  model: "m",
  provider: "anthropic",
  source: "user",
  is_default: false,
  variation_groups: { speed: { normal: {}, fast: { service_tier: "priority" } } },
}

function mountEditor(props) {
  return mount(ModelEditor, {
    props: { backends: [{ name: "anthropic", backend_type: "anthropic" }], ...props },
    global: { plugins: [ElementPlus] },
  })
}

const action = (wrapper, name) => wrapper.find(`[data-action="${name}"]`)
const defaultTag = (wrapper) => wrapper.find("[data-default-tag]")

const DIALECT_BACKENDS = [
  { name: "gateway", backend_type: "openai" },
  { name: "another-gateway", backend_type: "openai" },
  { name: "anthropic", backend_type: "anthropic" },
]
const DIALECT_PRESET = {
  ...USER,
  provider: "gateway",
  api_dialect: null,
  effective_api_dialect: "gemini",
}
const dialectField = (wrapper) => wrapper.findComponent({ name: "ApiDialectField" })

describe("ModelEditor", () => {
  it("says that the provider of a preset is gone", () => {
    const gone = (preset, mode = "edit") =>
      mountEditor({ preset, mode }).find("[data-provider-gone]")
    const orphan = { ...USER, provider: "acme", provider_missing: true }
    expect(gone(orphan).text()).toBe("deleteProvider.gone:acme")
    expect(gone(USER).exists()).toBe(false)
    expect(gone(orphan, "new").exists()).toBe(false)
  })

  it("saves a raw preset dialect, including null for inherit, without saving the effective value", async () => {
    const wrapper = mountEditor({
      preset: DIALECT_PRESET,
      mode: "edit",
      backends: DIALECT_BACKENDS,
    })
    const field = dialectField(wrapper)
    await wrapper.vm.$nextTick()
    expect(field.get(".el-select__selected-item.el-select__placeholder").text()).toBe(
      "settings.apiDialect.inherit",
    )
    expect(field.get("[data-effective-api-dialect]").exists()).toBe(true)
    const options = field.findAllComponents({ name: "ElOption" })
    await options.find((option) => option.props("value") === "generic").trigger("click")
    await action(wrapper, "save").trigger("click")
    await options[0].trigger("click")
    await action(wrapper, "save").trigger("click")
    const payloads = wrapper.emitted("save").map(([payload]) => payload)
    expect(payloads.map((payload) => payload.api_dialect)).toEqual(["generic", null])
    for (const payload of payloads) expect(payload).not.toHaveProperty("effective_api_dialect")
    wrapper.unmount()
  })

  it("shows the dialect read-only for an OpenAI built-in preset", () => {
    const wrapper = mountEditor({
      preset: DIALECT_PRESET,
      mode: "view",
      backends: DIALECT_BACKENDS,
    })
    expect(dialectField(wrapper).getComponent({ name: "ElSelect" }).props("disabled")).toBe(true)
    expect(wrapper.find("[data-effective-api-dialect]").exists()).toBe(true)
    expect(action(wrapper, "save").exists()).toBe(false)
    wrapper.unmount()
  })

  it.each([
    ["gateway", null, null],
    ["another-gateway", "opencode-go", "opencode-go"],
    ["anthropic", "opencode-go", undefined],
  ])("clones to %s with a destination-appropriate raw dialect", async (provider, raw, expected) => {
    const draft = cloneOf({ ...DIALECT_PRESET, api_dialect: raw }, [], provider)
    const wrapper = mountEditor({ preset: draft, mode: "new", backends: DIALECT_BACKENDS })
    expect(draft).not.toHaveProperty("effective_api_dialect")
    expect(wrapper.find("[data-effective-api-dialect]").exists()).toBe(false)
    expect(dialectField(wrapper).exists()).toBe(expected !== undefined)
    await action(wrapper, "save").trigger("click")
    const [payload] = wrapper.emitted("save")[0]
    expect(payload.provider).toBe(provider)
    if (expected === undefined) expect(payload).not.toHaveProperty("api_dialect")
    else expect(payload.api_dialect).toBe(expected)
    expect(payload).not.toHaveProperty("effective_api_dialect")
    wrapper.unmount()
  })
  it("offers a read-only built-in preset as a default candidate and as a clone source", async () => {
    const wrapper = mountEditor({ preset: BUILTIN, mode: "view" })

    expect(defaultTag(wrapper).exists()).toBe(false)
    await action(wrapper, "set-default").trigger("click")
    await action(wrapper, "clone").trigger("click")

    expect(wrapper.emitted("set-default")).toEqual([[BUILTIN]])
    expect(wrapper.emitted("clone")).toEqual([[BUILTIN]])
    expect(action(wrapper, "save").exists()).toBe(false)
    expect(action(wrapper, "delete").exists()).toBe(false)
  })

  it("shows the default tag instead of the button for the current default", () => {
    const wrapper = mountEditor({ preset: { ...BUILTIN, is_default: true }, mode: "view" })

    expect(defaultTag(wrapper).exists()).toBe(true)
    expect(action(wrapper, "set-default").exists()).toBe(false)
  })

  it("offers neither default nor clone for an unsaved copy, even of the current default", () => {
    const wrapper = mountEditor({
      preset: { ...BUILTIN, name: "x-custom", source: "user", is_default: true },
      mode: "new",
    })

    expect(defaultTag(wrapper).exists()).toBe(false)
    expect(action(wrapper, "set-default").exists()).toBe(false)
    expect(action(wrapper, "clone").exists()).toBe(false)
  })

  it("offers clone and delete for a user preset and emits it whole", async () => {
    const wrapper = mountEditor({ preset: USER, mode: "edit" })

    await action(wrapper, "delete").trigger("click")
    await action(wrapper, "clone").trigger("click")

    expect(wrapper.emitted("delete")).toEqual([[USER]])
    expect(wrapper.emitted("clone")).toEqual([[USER]])
  })

  it("saves the form with its variation groups in wire shape", async () => {
    const wrapper = mountEditor({ preset: USER, mode: "edit" })

    await action(wrapper, "save").trigger("click")

    expect(wrapper.emitted("save")[0][0]).toMatchObject({
      name: "fast",
      model: "m",
      provider: "anthropic",
      variation_groups: USER.variation_groups,
    })
  })

  it("blocks saving while a variation is invalid and says why", async () => {
    const wrapper = mountEditor({
      preset: { ...USER, variation_groups: { "": { low: {} } } },
      mode: "edit",
    })

    expect(action(wrapper, "save").attributes("disabled")).toBeDefined()
    expect(wrapper.text()).toContain("settings.models.need.variations")
    expect(wrapper.find("[data-variation-issue]").text()).toContain(
      "settings.models.variations.issue.groupName",
    )
  })

  it("edits a one-target knob as a table and keeps the saved shape when a value changes", async () => {
    const wrapper = mountEditor({ preset: USER, mode: "edit" })

    const rows = wrapper.findAll("[data-variation-option]")
    expect(rows).toHaveLength(2)
    await rows[0].findAll("input")[1].setValue("flex")
    await action(wrapper, "save").trigger("click")

    expect(wrapper.emitted("save")[0][0].variation_groups).toEqual({
      speed: { normal: { service_tier: "flex" }, fast: { service_tier: "priority" } },
    })
  })

  it("adds a scale of options from a list of names", async () => {
    const wrapper = mountEditor({ preset: USER, mode: "edit" })

    await wrapper.find("input[data-knob-scale]").setValue("slow turbo")
    await wrapper.find("input[data-knob-scale]").trigger("keyup", { key: "Enter" })
    await action(wrapper, "save").trigger("click")

    expect(wrapper.emitted("save")[0][0].variation_groups.speed).toMatchObject({
      slow: { service_tier: "slow" },
      turbo: { service_tier: "turbo" },
    })
  })

  it("previews the request of the chosen option and the selector to type", async () => {
    const wrapper = mountEditor({ preset: USER, mode: "edit" })

    const fast = wrapper.findAll("[data-option-chip]").find((chip) => chip.text() === "fast")
    await fast.trigger("click")

    expect(wrapper.find("[data-selector]").text()).toBe("anthropic/fast@speed=fast")
    expect(wrapper.find("[data-diff]").text()).toContain("service_tier")
    expect(wrapper.find("[data-diff]").text()).toContain('"priority"')
  })

  it("shows the model window as a hint and warns above it, while still saving the larger length", async () => {
    const wrapper = mountEditor({
      preset: { ...USER, max_context: 400000, context_window: 1000000 },
      mode: "edit",
    })
    expect(wrapper.get("[data-context-window]").text()).toBe("settings.models.contextWindow:1M")
    expect(wrapper.find("[data-context-warning]").exists()).toBe(false)

    await wrapper.get('[data-field="max_context"] input').setValue("1500000")
    await wrapper.get('[data-field="max_context"] input').trigger("change")

    expect(wrapper.get("[data-context-warning]").text()).toContain("settings.models.contextOver:1M")
    expect(action(wrapper, "save").attributes("disabled")).toBeUndefined()
    await action(wrapper, "save").trigger("click")
    expect(wrapper.emitted("save")[0][0].max_context).toBe(1500000)
  })

  it("shows no window hint or warning when the window is unknown", () => {
    const wrapper = mountEditor({
      preset: { ...USER, max_context: 5000000, context_window: null },
      mode: "edit",
    })
    expect(wrapper.find("[data-context-window]").exists()).toBe(false)
    expect(wrapper.find("[data-context-warning]").exists()).toBe(false)
  })

  it("keeps the window of a discovered draft and offers no context knob", async () => {
    const wrapper = mountEditor({
      preset: {
        name: "gpt-6-sol",
        model: "gpt-6-sol",
        provider: "anthropic",
        max_context: 2000000,
        context_window: 1000000,
        variation_groups: {
          reasoning: { low: { reasoning_effort: "low" }, high: { reasoning_effort: "high" } },
        },
      },
      mode: "new",
    })
    expect(wrapper.get("[data-context-warning]").exists()).toBe(true)
    expect(wrapper.text()).not.toContain("settings.models.variations.tpl.context")
    await action(wrapper, "save").trigger("click")
    expect(wrapper.emitted("save")[0][0]).toMatchObject({
      max_context: 2000000,
      variation_groups: {
        reasoning: { low: { reasoning_effort: "low" }, high: { reasoning_effort: "high" } },
      },
    })
  })
})
