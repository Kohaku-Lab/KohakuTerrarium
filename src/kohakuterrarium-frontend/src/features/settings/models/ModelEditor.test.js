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

/** The page of a model; with `all`, its fields behind "All settings" too. */
function mountEditor(props, all = false) {
  const wrapper = mount(ModelEditor, {
    props: { backends: [{ name: "anthropic", backend_type: "anthropic" }], ...props },
    global: { plugins: [ElementPlus] },
  })
  if (all) wrapper.get("[data-all-settings]").trigger("click")
  return all ? wrapper.vm.$nextTick().then(() => wrapper) : wrapper
}

const action = (wrapper, name) => wrapper.find(`[data-action="${name}"]`)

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
    const preset = { ...DIALECT_PRESET, api_dialect: "generic" }
    const props = { preset: DIALECT_PRESET, mode: "edit", backends: DIALECT_BACKENDS }
    const wrapper = await mountEditor(props, true)
    const field = dialectField(wrapper)
    await wrapper.vm.$nextTick()
    expect(field.get(".el-select__selected-item.el-select__placeholder").text()).toBe(
      "settings.apiDialect.inherit",
    )
    expect(field.get("[data-effective-api-dialect]").exists()).toBe(true)
    const options = field.findAllComponents({ name: "ElOption" })
    await options.find((option) => option.props("value") === "generic").trigger("click")
    await action(wrapper, "save").trigger("click")
    await wrapper.setProps({ preset })
    await options[0].trigger("click")
    await action(wrapper, "save").trigger("click")
    const payloads = wrapper.emitted("save").map(([payload]) => payload)
    expect(payloads.map((payload) => payload.api_dialect)).toEqual(["generic", null])
    for (const payload of payloads) expect(payload).not.toHaveProperty("effective_api_dialect")
    wrapper.unmount()
  })

  it.each([
    ["gateway", null, null],
    ["another-gateway", "opencode-go", "opencode-go"],
    ["anthropic", "opencode-go", undefined],
  ])("clones to %s with a destination-appropriate raw dialect", async (provider, raw, expected) => {
    const draft = cloneOf({ ...DIALECT_PRESET, api_dialect: raw }, [], provider)
    const props = { preset: draft, mode: "new", backends: DIALECT_BACKENDS }
    const wrapper = await mountEditor(props, true)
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
  it("keeps a usual setting of a built-in model at once under its own name, without what is typed below", async () => {
    const efforts = ["low", "high"].map((effort) => [
      effort,
      { "extra_body.output_config.effort": effort },
    ])
    const preset = {
      ...BUILTIN,
      built_in: true,
      extra_body: { thinking: "adaptive", output_config: { effort: "low" } },
      variation_groups: { reasoning: Object.fromEntries(efforts) },
    }
    const wrapper = await mountEditor({ preset, mode: "edit" }, true)
    await wrapper.get('input[placeholder="default / priority / flex"]').setValue("flex")
    await wrapper.get('[data-usual="reasoning"] [data-option="high"]').trigger("click")
    const [kept] = wrapper.emitted("save")[0]
    expect(kept).toMatchObject({
      name: BUILTIN.name,
      provider: "anthropic",
      service_tier: "",
      extra_body: { thinking: "adaptive", output_config: { effort: "high" } },
      variation_groups: preset.variation_groups,
    })
    expect(action(wrapper, "save").exists()).toBe(true)
  })

  it("says what a model lacks, and offers it for use only when it can be used", async () => {
    const wrapper = mountEditor({ preset: { ...BUILTIN, available: false }, mode: "edit" })
    expect(wrapper.find('[data-action="set-default"]').exists()).toBe(false)
    await wrapper.get("[data-locked] button").trigger("click")
    expect(wrapper.emitted("configure")).toEqual([["anthropic"]])
    await wrapper.setProps({ preset: { ...BUILTIN, available: true } })
    expect(wrapper.find("[data-locked]").exists()).toBe(false)
    expect(wrapper.find('[data-action="set-default"]').exists()).toBe(true)
    await wrapper.setProps({ uses: ["default"] })
    expect(wrapper.find('[data-action="set-default"]').exists()).toBe(false)
  })

  it("saves what the user pays, and nothing for empty fields", async () => {
    const preset = { ...USER, price: { input: 0.4, output: 1.2 } }
    const wrapper = await mountEditor({ preset, mode: "edit" }, true)
    const field = (part) =>
      wrapper
        .findAllComponents({ name: "ElInputNumber" })
        .find((one) => one.attributes("data-field") === `price.${part}`)
    expect(field("input").props("modelValue")).toBe(0.4)
    field("cached").vm.$emit("update:modelValue", 0)
    await wrapper.vm.$nextTick()
    await action(wrapper, "save").trigger("click")
    // What comes out has a price as well, or the whole is empty.
    field("output").vm.$emit("update:modelValue", null)
    await wrapper.vm.$nextTick()
    expect(action(wrapper, "save").attributes("disabled")).toBeDefined()
    for (const part of ["input", "cached"]) {
      field(part).vm.$emit("update:modelValue", null)
      await wrapper.vm.$nextTick()
    }
    await action(wrapper, "save").trigger("click")
    const saved = wrapper.emitted("save").map(([payload]) => payload.price)
    expect(saved).toEqual([{ input: 0.4, cached: 0, output: 1.2 }, null])
  })

  it("blocks saving while a variation is invalid and says why", async () => {
    const preset = { ...USER, variation_groups: { "": { low: {} } } }
    const wrapper = await mountEditor({ preset, mode: "new" }, true)

    expect(action(wrapper, "save").attributes("disabled")).toBeDefined()
    expect(wrapper.text()).toContain("settings.models.need.variations")
    expect(wrapper.find("[data-variation-issue]").text()).toContain(
      "settings.models.variations.issue.groupName",
    )
  })

  it("edits a one-target knob as a table and keeps the saved shape when a value changes", async () => {
    const wrapper = await mountEditor({ preset: USER, mode: "edit" }, true)

    const rows = wrapper.findAll("[data-variation-option]")
    expect(rows).toHaveLength(2)
    await rows[0].findAll("input")[1].setValue("flex")
    await action(wrapper, "save").trigger("click")

    expect(wrapper.emitted("save")[0][0].variation_groups).toEqual({
      speed: { normal: { service_tier: "flex" }, fast: { service_tier: "priority" } },
    })
  })

  it("adds a scale of options from a list of names", async () => {
    const wrapper = await mountEditor({ preset: USER, mode: "edit" }, true)

    await wrapper.find("input[data-knob-scale]").setValue("slow turbo")
    await wrapper.find("input[data-knob-scale]").trigger("keydown", { key: "Enter" })
    await action(wrapper, "save").trigger("click")

    expect(wrapper.emitted("save")[0][0].variation_groups.speed).toMatchObject({
      slow: { service_tier: "slow" },
      turbo: { service_tier: "turbo" },
    })
  })

  it("previews the request of the chosen option and the selector to type", async () => {
    const wrapper = await mountEditor({ preset: USER, mode: "edit" }, true)

    const fast = wrapper.get('[data-variation-preview] [data-option="fast"]')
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
    expect(wrapper.text()).toContain("settings.models.contextWindow:1M")
    expect(wrapper.text()).not.toContain("settings.models.contextOver")

    await wrapper.get('[data-field="max_context"] input').setValue("1500000")
    await wrapper.get('[data-field="max_context"] input').trigger("change")

    expect(wrapper.text()).toContain("settings.models.contextOver:1M")
    expect(wrapper.emitted("save")[0][0].max_context).toBe(1500000)
  })

  it.each([
    ["codex", ["reasoning_effort", "service_tier"], ["reasoning_effort", "service_tier"]],
    ["gateway", ["max_output", "temperature", "service_tier"], ["temperature", "service_tier"]],
    ["of a package", undefined, ["temperature", "reasoning_effort", "service_tier"]],
  ])("shows only the fields that the provider %s sends", async (name, model_fields, shown) => {
    const backends = [{ name, backend_type: "openai", model_fields }]
    const preset = { ...USER, provider: name }
    const wrapper = await mountEditor({ preset, mode: "edit", backends }, true)
    const fields = ["temperature", "reasoning_effort", "service_tier"]
    expect(fields.filter((one) => wrapper.find(`[data-field="${one}"]`).exists())).toEqual(shown)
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
    expect(wrapper.text()).toContain("settings.models.contextOver:1M")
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
