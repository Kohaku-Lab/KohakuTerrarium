import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

import "@/platform/i18n/settingsTexts"
import ModuleSettings from "./ModuleSettings.vue"
import { moduleEntries, settingsPlace } from "./moduleEntries"
import { activeSection } from "@/features/settings/store/settingsNav"
import { moduleDefaultsAPI } from "@/platform/api/api"

vi.mock("@/platform/api/api", () => ({
  moduleAPI: { list: vi.fn(), setOptions: vi.fn(), toggle: vi.fn() },
  moduleDefaultsAPI: { list: vi.fn(), patch: vi.fn(async () => ({})) },
}))
vi.mock("@/platform/ws/serverChanges/feed", () => ({ watchKind: () => () => {} }))

const plugin = (name, more = {}) => ({
  type: "plugin",
  name,
  schema: {},
  options: {},
  enabled: true,
  ...more,
})
const listed = () => [
  plugin("browser", { group: "screens", group_order: 2, standing: "missing" }),
  plugin("budget"),
  plugin("computer", {
    group: "screens",
    group_order: 1,
    standing: "closed",
    settings_at: "computer/computer-places",
  }),
  plugin("rain", { group: "Weather" }),
  plugin("repeat_guard", { listed: false }),
]

beforeEach(() => {
  setActivePinia(createPinia())
  moduleDefaultsAPI.list.mockResolvedValue(listed())
})

it("makes one entry of the plugins of a group, where the first of them stands, and none of an unlisted one", () => {
  const entries = moduleEntries(listed()).map((one) => one.modules.map((m) => m.name))
  expect(entries).toEqual([["computer", "browser"], ["budget"], ["rain"]])
})

it("reads the section and the card, also of a section a package adds", () => {
  const places = ["computer/computer-places", "ext:sky/stations/near", "ext:sky/stations", ""]
  expect(places.map((settings_at) => settingsPlace({ settings_at }))).toEqual([
    { section: "computer", anchor: "computer-places" },
    { section: "ext:sky/stations", anchor: "near" },
    { section: "ext:sky/stations", anchor: "" },
    null,
  ])
})

it("shows a group with a switch for each plugin, what each does, and one way to its settings", async () => {
  const wrapper = mount(ModuleSettings, { global: { stubs: { ElSwitch: true, ElInput: true } } })
  await flushPromises()
  await wrapper
    .findAll("button")
    .find((one) => one.text().includes("Plugins"))
    .trigger("click")
  await flushPromises()
  const said = wrapper.text()
  expect(said.indexOf("Computer and browser")).toBeLessThan(said.indexOf("Its own computer"))
  expect(said).toContain("No computer to work at is turned on.")
  expect(said).toContain("The browser is turned on, but there is none yet.")
  expect(said).toContain("Weather")
  expect(said).not.toContain("repeat_guard")
  const lead = wrapper.findAll("[data-action='open-settings']")
  expect(lead).toHaveLength(1)
  await lead[0].trigger("click")
  expect(activeSection.value).toBe("computer")
})
