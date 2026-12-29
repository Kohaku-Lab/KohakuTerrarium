import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { expect, it, vi } from "vitest"
import { h, reactive } from "vue"

const MODELS = vi.hoisted(() =>
  ["garnet", "opal"].map((name) => ({
    provider: "mine",
    name,
    model: name,
    available: true,
    variation_groups: {
      reasoning: { low: { "extra_body.effort": "low" }, high: { "extra_body.effort": "high" } },
    },
  })),
)
vi.mock("@/features/studio/store/api", () => ({ catalogAPI: { models: async () => MODELS } }))
vi.mock("@/platform/api/api", async (original) => {
  const { configAPI, settingsAPI, ...rest } = await original()
  return {
    ...rest,
    configAPI: { ...configAPI, getModels: async () => MODELS },
    settingsAPI: { ...settingsAPI, getBackends: async () => ({ backends: [] }) },
  }
})

import EngineSection from "./EngineSection.vue"
import ModelField from "./ModelField.vue"

it("a creature's config says the effort once, and choosing the same model again keeps its options", async () => {
  setActivePinia(createPinia())
  const controller = reactive({ llm: "mine/garnet", reasoning_effort: "low" })
  const patch = (path, value) => {
    const key = path.replace("controller.", "")
    if (value === undefined) delete controller[key]
    else controller[key] = value
  }
  const given = () => ({ config: { controller }, onPatch: patch })
  const wrapper = mount(
    { render: () => h(ModelField, given(), { more: () => h(EngineSection, given()) }) },
    {
      global: {
        stubs: {
          ListPopover: { template: "<div><slot name='reference' /><slot /></div>" },
          ElDrawer: { template: '<div v-if="$attrs.modelValue" role="dialog"><slot /></div>' },
        },
      },
    },
  )
  await flushPromises()
  const efforts = () => wrapper.findAll("select").length
  expect(efforts()).toBe(1)

  await wrapper.get("[data-test=creature-model-options] .model-pill").trigger("click")
  await flushPromises()
  const panel = wrapper.get("[role=dialog]")
  await panel.findAll("[data-test=model-variations] button").at(-1).trigger("click")
  await panel.findAll("button").at(-1).trigger("click")
  await flushPromises()
  expect(controller).toEqual({ llm: "mine/garnet@reasoning=high" })
  expect(efforts()).toBe(0)

  await wrapper.get("[data-test='creature-model-mine/garnet']").trigger("click")
  expect(controller.llm).toBe("mine/garnet@reasoning=high")
  await wrapper.get("[data-test='creature-model-mine/opal']").trigger("click")
  expect(controller.llm).toBe("mine/opal")
  wrapper.unmount()
})
