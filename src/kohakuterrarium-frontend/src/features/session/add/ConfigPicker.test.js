import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const configs = vi.hoisted(() => ({ rows: [] }))
const told = vi.hoisted(() => new Map())
vi.mock("@/platform/ws/serverChanges/feed", () => ({
  watchKind: (kind, watcher) => (told.set(kind, watcher), () => told.delete(kind)),
}))
vi.mock("@/platform/api/api", async (load) => ({
  ...(await load()),
  configAPI: { listCreatures: async () => configs.rows, listTerrariums: async () => configs.rows },
}))

const api = vi.hoisted(() => ({ view: vi.fn(), detect: vi.fn() }))
vi.mock("@/features/setup/setupApi", () => ({ setupAPI: api }))

import ConfigPicker from "./ConfigPicker.vue"
import { setup } from "@/features/setup/state"
import { ownerView } from "@/features/setup/testing"
import { useAuthStore } from "@/platform/hosts/auth"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

beforeEach(() => {
  setActivePinia(createPinia())
  setup.view = null
  api.view.mockReset().mockResolvedValue(ownerView({ needed: false, fresh: false }))
  api.detect.mockReset()
})

it("has the creatures of KT to choose from when a link opens it before the first run was shown", async () => {
  configs.rows = []
  api.view.mockResolvedValue(ownerView({ needed: true, searched: false }))
  api.detect.mockImplementation(async () => {
    configs.rows = [{ name: "general", path: "@kt-biome/creatures/general" }]
    return ownerView({ needed: true, searched: true })
  })
  const first = mount(ConfigPicker, { props: { onNode: "_host", siteRequired: true } })
  await flushPromises()
  expect(first.text()).toContain("general")
})

it("leads to the library where nothing is installed, not where the filter finds nothing", async () => {
  configs.rows = [{ name: "general", path: "/g" }]
  const some = mount(ConfigPicker)
  await flushPromises()
  await some.find("input").setValue("zzz")
  expect(some.find("[data-test=add-library]").exists()).toBe(false)

  expect(some.text()).toContain("No configs found.")

  configs.rows = []
  const none = mount(ConfigPicker)
  await flushPromises()
  expect(none.text()).toContain("Nothing here yet.")
  await none.find("[data-test=add-library]").trigger("click")
  expect(useTabsStore().byId.catalog).toBeTruthy()
  expect(none.emitted("left")).toHaveLength(1)
})

it("says what a start brings to another machine", async () => {
  configs.rows = [
    { name: "there", path: "/there" },
    { name: "owl", path: "@woods/creatures/owl", from_here: true, installs: "woods" },
    { name: "heron", path: "@/creatures/heron", from_here: true },
  ]
  const picker = mount(ConfigPicker, { props: { onNode: "desk" } })
  await flushPromises()
  const brings = (name) => picker.find(`[data-test=add-brings-${name}]`)
  expect(brings("there").exists()).toBe(false)
  expect(brings("owl").text()).toContain("woods")
  expect(brings("heron").text()).toContain("desk")
})

it("shows a package that is installed while it is open", async () => {
  configs.rows = []
  const picker = mount(ConfigPicker)
  await flushPromises()
  configs.rows = [{ name: "general", path: "/g" }]
  told.get("packages").changed()
  await flushPromises()
  expect(picker.text()).toContain("general")
})

it("asks an account that installs nothing here to talk to whoever runs the server", async () => {
  configs.rows = []
  useAuthStore().$patch({
    capabilitiesByHost: { _same_origin: { multi_user: { enabled: true } } },
    sameOriginUser: { id: 2, username: "tom", role: "user" },
  })
  const none = mount(ConfigPicker)
  await flushPromises()
  expect(none.find("[data-test=add-library]").exists()).toBe(false)
  expect(none.text()).toContain("Ask the person who runs this server")
})
