/** The model of a creature, with its options, is chosen in Status and in Settings as in the message box. */

import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"
import { h } from "vue"

const server = vi.hoisted(() => ({ models: {}, refuses: "" }))
const LISTED = vi.hoisted(() => {
  const reasoning = Object.fromEntries(
    ["low", "medium", "high"].map((level) => [level, { "extra_body.effort": level }]),
  )
  return [
    {
      name: "garnet",
      max_context: 200000,
      context_window: 400000,
      variation_groups: { reasoning },
    },
    { name: "opal", max_context: 128000, variation_groups: { reasoning } },
    { name: "plain", max_context: 64000 },
  ].map((one) => ({ ...one, provider: "mine", model: one.name, available: true }))
})
vi.mock("@/platform/device/useDensity", async () => {
  const { ref } = await import("vue")
  return { useDensity: () => ({ isCompact: ref(false), isExpansive: ref(false) }) }
})
vi.mock("@/platform/api/api", async (original) => {
  const { configAPI, settingsAPI, terrariumAPI, ...rest } = await original()
  return {
    ...rest,
    configAPI: { ...configAPI, getModels: async () => LISTED },
    settingsAPI: {
      ...settingsAPI,
      getBackends: async () => ({ backends: [] }),
      getDefaultModel: async () => ({ default_model: "mine/plain" }),
    },
    terrariumAPI: {
      ...terrariumAPI,
      getPictures: async () => ({ has: false }),
      getCreatureKeys: async () => ({ keys: [] }),
      switchCreatureModel: async (_sid, name, model) => {
        if (name === server.refuses) throw Error("no key")
        server.models[name] = model
        return { model }
      },
    },
  }
})

import { _resetModelInventoryForTests } from "@/features/models/inventory/modelInventory"
import ComposerModelPicker from "@/features/session/chat/composer/ComposerModelPicker.vue"
import ModelSection from "@/features/session/settings/ModelSection.vue"
import AgentsTable from "@/features/session/status/AgentsTable.vue"
import { mountInSession, phoneChat } from "@/features/session/testing/phoneHost"
import { fireModelConfigOpen } from "@/state/palette/layoutEvents"

const CREATURES = [
  { name: "lead", is_privileged: true, llm_name: "mine/garnet@reasoning=high,context=300000" },
  { name: "worker", llm_name: "mine/plain" },
  { name: "visitor", guest: true },
  { name: "far", status: "away", llm_name: "mine/plain" },
]
const STUBS = {
  ElDrawer: { template: '<div v-if="$attrs.modelValue" role="dialog"><slot /></div>' },
  ElInput: {
    props: ["modelValue"],
    emits: ["update:modelValue"],
    template: `<input :value="modelValue" @input="$emit('update:modelValue', $event.target.value)" />`,
  },
  ElButton: {
    props: ["disabled"],
    template: '<button :disabled="disabled"><slot /></button>',
  },
}

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  _resetModelInventoryForTests()
  Object.assign(server, { models: {}, refuses: "" })
})

async function open(component) {
  const instance = { id: "g1", graph_id: "g1", creatures: CREATURES }
  const { wrapper } = mountInSession(component, { instance, chat: phoneChat(), stubs: STUBS })
  await flushPromises()
  const panels = () => wrapper.findAll("[role=dialog]")
  const press = async (one) => {
    await one.trigger("click")
    await flushPromises()
  }
  return {
    wrapper,
    panels,
    press,
    pill: (name) =>
      wrapper.find(`[data-test='status-model-${name}'], [data-test='v2-settings-pick-${name}']`),
    model: (name) =>
      press(
        panels()[0]
          .findAll(".model-row")
          .find((row) => row.text().startsWith(name)),
      ),
    option: (name) =>
      press(
        panels()[0]
          .findAll("[data-test=model-variations] button")
          .find((one) => one.text() === name),
      ),
    context: (length) => panels()[0].get("[data-test=model-context-input]").setValue(length),
    chosen: () => panels()[0].get("code").text(),
    cancel: () => press(panels()[0].findAll("button").at(-2)),
    use: () => press(panels()[0].findAll("button").at(-1)),
  }
}

it("Status opens the panel of one creature: nothing is lost by a look, and model, effort and context go to the server as one", async () => {
  const { wrapper, panels, pill, press, model, option, context, chosen, cancel, use } =
    await open(AgentsTable)
  expect(panels()).toHaveLength(0)
  // Who runs elsewhere, or somewhere that is away, has nothing to choose here.
  expect(["visitor", "far"].filter((name) => pill(name).exists())).toEqual([])

  await press(pill("lead"))
  expect(panels()).toHaveLength(1)
  expect(chosen()).toBe(CREATURES[0].llm_name)
  await option("low")
  await cancel()
  expect(server.models).toEqual({})
  expect(pill("lead").attributes("title")).toBe(CREATURES[0].llm_name)

  await press(pill("worker"))
  expect(panels()).toHaveLength(1)
  expect(chosen()).toBe("mine/plain")
  await model("opal")
  await option("high")
  await context("100k")
  await use()
  expect(server.models).toEqual({ worker: "mine/opal@reasoning=high,context=100000" })
  expect(panels()).toHaveLength(0)
  expect(pill("worker").attributes("title")).toBe(server.models.worker)
  wrapper.unmount()
})

it("the shortcut of the message box opens its panel alone, also after one was open in Status", async () => {
  const Both = { render: () => [h(ComposerModelPicker, { tabKey: "root" }), h(AgentsTable)] }
  const { wrapper, panels, pill, press, chosen, cancel } = await open(Both)
  await press(pill("lead"))
  await cancel()
  fireModelConfigOpen({ instanceId: "g1", tab: "root" })
  await flushPromises()
  expect(panels()).toHaveLength(1)
  expect(chosen()).toBe(CREATURES[0].llm_name)
  wrapper.unmount()
})

it("Settings keeps the choices with their options until Apply, takes them back, and leaves one that failed", async () => {
  const { wrapper, pill, press, model, option, context, chosen, use } = await open(ModelSection)
  const button = (place) => wrapper.findAll("button").at(place)
  const [reset, apply] = [() => press(button(-2)), () => press(button(-1))]

  await press(pill("lead"))
  expect(chosen()).toBe(CREATURES[0].llm_name)
  await option("low")
  await use()
  expect(server.models).toEqual({})
  await reset()
  expect(pill("lead").attributes("title")).toBe(CREATURES[0].llm_name)

  await press(pill("lead"))
  await option("medium")
  await use()
  await press(pill("worker"))
  await model("opal")
  await context("100k")
  await use()
  server.refuses = "lead"
  await apply()
  expect(server.models).toEqual({ worker: "mine/opal@context=100000" })
  server.refuses = ""
  await apply()
  expect(server.models.lead).toBe("mine/garnet@reasoning=medium,context=300000")
  expect(button(-1).attributes("disabled")).toBeDefined()
  wrapper.unmount()
})
