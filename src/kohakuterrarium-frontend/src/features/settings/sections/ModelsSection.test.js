import { flushPromises, mount } from "@vue/test-utils"
import ElementPlus from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const server = vi.hoisted(() => ({ presets: [] }))
vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  configAPI: { getModels: async () => structuredClone(server.presets) },
  settingsAPI: {
    saveProfile: async (payload) => {
      const { create_only, ...profile } = payload
      const at = server.presets.findIndex((one) => one.name === profile.name)
      server.presets[at] = { ...server.presets[at], ...structuredClone(profile) }
    },
  },
}))
const watched = vi.hoisted(() => [])
vi.mock("@/platform/ws/serverChanges/feed", () => ({
  watchKind(kind, watcher) {
    watched.push({ kind, watcher })
    return () => {}
  },
}))

import ModelsSection from "./ModelsSection.vue"

const preset = (name, extra = {}) => ({
  name,
  model: `${name}-model`,
  provider: "gateway",
  source: "user",
  is_default: false,
  reasoning_effort: "low",
  extra_body: {},
  variation_groups: { speed: { fast: { service_tier: "priority" } } },
  ...extra,
})

/** Somebody else saved a setting: the open pages read their lists again. */
async function change(name, fields) {
  Object.assign(
    server.presets.find((one) => one.name === name),
    fields,
  )
  for (const { kind, watcher } of watched) if (kind === "settings") watcher.changed()
  await flushPromises()
}

async function openSection() {
  const section = mount(ModelsSection, {
    props: { backends: [{ name: "gateway", backend_type: "openai" }] },
    global: { plugins: [ElementPlus], stubs: { CompactModel: true } },
  })
  await flushPromises()
  const pick = (name) =>
    section.get(`[data-control="model.pick:gateway/${name}"]`).trigger("click").then(flushPromises)
  const model = () => section.get('[data-field="model"]')
  const effort = () => section.get('input[placeholder="low / medium / high"]')
  const option = () => section.get("[data-variation-option]").findAll("input")[1]
  const save = () => section.get('[data-action="save"]').trigger("click").then(flushPromises)
  await pick("one")
  return { section, pick, model, effort, option, save }
}

beforeEach(() => {
  setActivePinia(createPinia())
  watched.length = 0
  server.presets = [preset("one"), preset("two")]
})

it("keeps what is being typed when the list is read again, and shows the rest as it is now", async () => {
  const { section, model, effort, option } = await openSection()
  await model().setValue("typed-model")
  await option().setValue("flex")
  await change("one", { reasoning_effort: "high" })
  expect(model().element.value).toBe("typed-model")
  expect(option().element.value).toBe("flex")
  expect(effort().element.value).toBe("high")
  // Another key saved in Settings reads the list as well.
  await section.setProps({ backends: [{ name: "gateway", backend_type: "openai" }] })
  await flushPromises()
  expect(model().element.value).toBe("typed-model")
})

it("follows others again once what was typed is saved", async () => {
  const { model, effort, option, save } = await openSection()
  await model().setValue("typed-model")
  await option().setValue("flex")
  await save()
  await change("one", {
    model: "from-a-gem",
    variation_groups: { speed: { fast: { service_tier: "default" } } },
  })
  expect(model().element.value).toBe("from-a-gem")
  expect(option().element.value).toBe("default")
  expect(effort().element.value).toBe("low")
})

it("shows another model as it is saved, whatever was typed in the one before", async () => {
  const { pick, model } = await openSection()
  await model().setValue("typed-model")
  await pick("two")
  expect(model().element.value).toBe("two-model")
  await pick("one")
  expect(model().element.value).toBe("one-model")
})
