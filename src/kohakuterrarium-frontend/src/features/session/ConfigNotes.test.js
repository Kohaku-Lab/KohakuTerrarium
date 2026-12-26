import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeAll, beforeEach, expect, it, vi } from "vitest"
import { computed, defineComponent, h, nextTick, ref } from "vue"

import ConfigNotes from "./ConfigNotes.vue"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { useLocaleStore } from "@/platform/i18n/locale"
import { loadLocale } from "@/platform/i18n/locales"

beforeAll(() => loadLocale("zh-TW"))

const FILE = "C:\\Users\\me\\bots\\alice\\config.yaml: "
const SLIP = {
  text: `${FILE}\`trigers\` is unknown`,
  said: { "zh-TW": `${FILE}不認得 \`trigers\`` },
}
const OTHER = { text: `${FILE}\`tols\` is unknown`, said: {} }
const TOOL = { text: "Unknown built-in tool: 'reed'", said: {} }
const creature = (name, ...config_notes) => ({ name, creature_id: `${name}_1`, config_notes })
const session = (id, ...creatures) => ({ id, creatures })

const registry = vi.hoisted(() => ({ newer: vi.fn(), update: vi.fn() }))
vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  registryAPI: registry,
}))

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  useLocaleStore().setLocale("en")
})

function open(instance) {
  const shown = ref(instance)
  const Host = defineComponent({
    setup() {
      const chat = { messagesByTab: {} }
      provideSessionV2(
        createSessionV2({ instance: computed(() => shown.value), instanceId: ref("g1"), chat }),
      )
      return () => h(ConfigNotes)
    },
  })
  const wrapper = mount(Host)
  const lines = () => wrapper.findAll("[data-test=config-note]").map((line) => line.text())
  const press = (what) => wrapper.find(`[data-test=config-notes-${what}]`).trigger("click")
  return { shown, wrapper, lines, press }
}

it("says the first note in the user's language, all of them when asked", async () => {
  useLocaleStore().setLocale("zh-TW")
  const { wrapper, lines, press } = open(session("g1", creature("alice", SLIP, OTHER, TOOL)))
  expect(lines()).toEqual(["config.yaml: 不認得 `trigers`"])
  expect(wrapper.find("[data-test=config-notes-more]").text()).toContain("2")
  await press("more")
  // Opened, it names the folder once; what nobody translated stays English.
  expect(lines()).toEqual([SLIP.said["zh-TW"], "config.yaml: `tols` is unknown", TOOL.text])
})

it("stays away in a session once dismissed, until something else is wrong", async () => {
  const { shown, lines, press } = open(session("g1", creature("alice", SLIP)))
  await press("close")
  expect(lines()).toEqual([])
  expect(open(session("g1", creature("alice", SLIP))).lines()).toEqual([])
  expect(open(session("g2", creature("alice", SLIP))).lines()).toHaveLength(1)
  shown.value = session("g1", creature("alice", SLIP), creature("bob", TOOL))
  await Promise.resolve()
  expect(open(shown.value).lines()).toEqual([`bob: ${TOOL.text}`])
})

it("says one note of two creatures once, and nothing where there is none", () => {
  const { lines, wrapper } = open(session("g1", creature("alice", TOOL), creature("bob", TOOL)))
  expect(lines()).toEqual([`alice and bob: ${TOOL.text}`])
  expect(wrapper.find("[data-test=config-notes-more]").exists()).toBe(false)
  expect(open(session("g1", { name: "carol" })).lines()).toEqual([])
})

it("updates the package that a note is about, where there is something newer", async () => {
  const of = (name) => ({ text: `a.b of the package ${name} 1.0 is old`, said: {}, package: name })
  registry.newer.mockResolvedValue({ packages: [{ name: "plants", version: "1.1" }] })
  registry.update.mockResolvedValue({ status: "ok", complete: true, notes: [] })
  const update = ({ wrapper }) => wrapper.find("[data-test=config-notes-update]")
  const own = open(session("g1", creature("bob", of("mine"))))
  const there = { ...creature("bob", of("plants")), home_node: "laptop" }
  const elsewhere = open(session("g2", there))
  const shown = open(session("g3", creature("alice", of("plants"), of("mine"))))
  await flushPromises()
  expect([own, elsewhere].map((one) => update(one).exists())).toEqual([false, false])
  expect(update(shown).text()).toContain("plants")
  registry.newer.mockResolvedValue({ packages: [] })
  await update(shown).trigger("click")
  await vi.waitFor(() => expect(update(shown).exists()).toBe(false))
  expect(registry.update).toHaveBeenCalledWith("plants")
})

it("names no creature for what the recipe of the team says, and none twice", async () => {
  const wire = { text: "C:\\team\\terrarium.yaml: 'a' is wired to 'z'", said: {}, of_recipe: true }
  const slip = { text: "creature 'bob': `tols` is unknown", said: {} }
  const { shown, lines } = open(session("g1", creature("root", wire), creature("bob", TOOL)))
  expect(lines()).toEqual(["terrarium.yaml: 'a' is wired to 'z'"])
  shown.value = session("g1", creature("root"), creature("bob", slip))
  await nextTick()
  expect(lines()).toEqual([slip.text])
})
