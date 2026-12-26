import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const row = (provider, model, more = {}) => ({
  selector: `${provider}/${model}`,
  provider,
  provider_title: provider,
  model,
  name: model,
  available: true,
  references: 5,
  ...more,
})
const server = vi.hoisted(() => ({ told: null, sent: [], models: [] }))
vi.mock("@/platform/api/api", () => ({
  terrariumAPI: {
    getPictures: async () => server.told,
    setPictures: async (_sid, _name, changes) => {
      server.sent.push(changes)
      server.told = { ...server.told, ...changes, whose: "here" }
      return server.told
    },
  },
  settingsAPI: {
    getPictureSettings: async () => ({ models: server.models, providers: [] }),
  },
}))
vi.mock("@/platform/hosts/auth", () => ({ useAuthStore: () => ({ mayChangeHost: true }) }))

import CreaturePictures from "./CreaturePictures.vue"
import PicturesRow from "./PicturesRow.vue"
import { usePictures } from "./usePictures"

const Host = {
  components: { CreaturePictures },
  setup: () => ({
    pictures: usePictures(
      () => "s1",
      () => "alice",
    ),
  }),
  template: '<CreaturePictures v-if="pictures.told.value" :pictures="pictures" />',
}
async function open() {
  const page = mount(Host, { global: { stubs: { ElSelect: true, ElOption: true } } })
  await flushPromises()
  const press = async (name) => {
    await page.find(`[data-test="${name}"]`).trigger("click")
    await flushPromises()
  }
  return { page, press }
}

beforeEach(() => {
  setActivePinia(createPinia())
  server.sent = []
  server.models = [row("gemini", "banana"), row("openai", "gpt", { available: false })]
  server.told = {
    has: true,
    model: "gemini/banana",
    name: "banana",
    works: true,
    whose: "settings",
    last_pictures: -1,
    last_whose: "nobody",
    references: 5,
  }
})

it("marks the model of this conversation only, and goes back to the settings with null", async () => {
  const { page, press } = await open()
  const pressed = (name) => page.find(`[data-test="${name}"]`).attributes("aria-pressed")
  expect([pressed("picture-follow"), pressed("picture-gemini/banana")]).toEqual(["true", "false"])
  await press("picture-gemini/banana")
  expect([pressed("picture-follow"), pressed("picture-gemini/banana")]).toEqual(["false", "true"])
  await press("picture-follow")
  expect(server.sent).toEqual([{ model: "gemini/banana" }, { model: null }])
})

it("keeps those without a key behind one row, and does not choose one of them", async () => {
  const { page, press } = await open()
  expect(page.find('[data-test="picture-openai/gpt"]').exists()).toBe(false)
  await press("picture-locked")
  await press("picture-openai/gpt")
  expect(server.sent).toEqual([])
})

it("names no model and no service while none can draw", async () => {
  server.models = [row("openai", "gpt", { available: false })]
  server.told = { ...server.told, model: "", name: "", works: false, whose: "nobody" }
  const { page } = await open()
  expect(page.find('[data-test="picture-follow"]').text()).toContain("None yet")
  const shown = mount(PicturesRow, { props: { told: server.told } }).text()
  expect(shown).toContain("None yet")
  for (const text of [shown, page.text()]) expect(text).not.toContain("signed in to")
})

it("shows nothing for a creature that cannot draw", async () => {
  server.told = { has: false }
  const { page } = await open()
  expect(page.find('[data-test="picture-choices"]').exists()).toBe(false)
})
