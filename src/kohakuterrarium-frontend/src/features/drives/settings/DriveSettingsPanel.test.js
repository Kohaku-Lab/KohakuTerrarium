/** The Drives in the settings, against a machine that keeps what is saved. */

import { flushPromises, mount } from "@vue/test-utils"
import { afterEach, beforeAll, beforeEach, expect, it, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"
import ElementPlus, { ElMessage } from "element-plus"

const machine = vi.hoisted(() => ({}))
vi.mock("@/features/drives/store/driveSettingsApi", () => ({
  driveSettingsAPI: {
    status: async () => ({
      settings_revision: machine.revision,
      registrations: ["goal", "generic", "custom"].map((name) => ({
        name,
        kind: name,
        source: name === "custom" ? "package" : "builtin",
        package: null,
        description: `${name} of the server`,
        conflict: false,
        loaded: true,
      })),
    }),
    getConfig: async () => {
      if (machine.fails) throw { response: { status: 500, data: { detail: "upstream boom" } } }
      return { settings: JSON.parse(JSON.stringify(machine.settings)), revision: machine.revision }
    },
    save: async (settings, { expectedRevision }) => {
      if (expectedRevision !== machine.revision) throw { response: { status: 409, data: {} } }
      machine.settings = JSON.parse(JSON.stringify(settings))
      machine.revision += "+"
      return { revision: machine.revision }
    },
    apply: async () => ({ result: machine.result, warnings: [] }),
  },
}))

import DriveSettingsPanel from "./DriveSettingsPanel.vue"
import { useLocaleStore } from "@/platform/i18n/locale"
import { loadLocale } from "@/platform/i18n/locales"

beforeAll(() => loadLocale("zh-CN"))

const at = (panel, name) => panel.find(`[data-test="${name}"]`)
const isOn = (panel, name) => at(panel, name).classes("is-checked")
async function open() {
  const panel = mount(DriveSettingsPanel, { global: { plugins: [ElementPlus] } })
  await flushPromises()
  return panel
}
async function flip(panel, name) {
  await at(panel, name).find(".el-switch__core").trigger("click")
  await flushPromises()
}

beforeEach(() => {
  setActivePinia(createPinia())
  Object.assign(machine, {
    revision: "v1",
    fails: false,
    result: "applied_live",
    settings: { schema_version: 1, runtime: { enabled: false, retry: {} }, registrations: {} },
  })
  for (const kind of ["success", "error", "warning"])
    vi.spyOn(ElMessage, kind).mockImplementation(() => {})
})
afterEach(() => vi.restoreAllMocks())

it("keeps every switch at once, and shows it when it is opened again", async () => {
  const panel = await open()
  expect(at(panel, "drive-kind-goal").exists()).toBe(false)
  await flip(panel, "drive-runtime")
  expect(machine.settings.runtime.enabled).toBe(true)
  expect([isOn(panel, "drive-kind-goal"), isOn(panel, "drive-kind-custom")]).toEqual([true, false])
  await flip(panel, "drive-wake-goal")
  expect(machine.settings.registrations.goal.unconditional_wake).toBe(true)
  expect(machine.settings.registrations.generic.unconditional_wake).toBeFalsy()
  setActivePinia(createPinia())
  const again = await open()
  expect([isOn(again, "drive-wake-goal"), isOn(again, "drive-wake-generic")]).toEqual([true, false])
})

it("shows the settings of somebody else instead of saving over them", async () => {
  const panel = await open()
  machine.settings.runtime = { enabled: false, dispatcher_concurrency: 9, retry: {} }
  machine.revision = "theirs"
  await flip(panel, "drive-runtime")
  expect(machine.settings.runtime).toMatchObject({ enabled: false, dispatcher_concurrency: 9 })
  expect(isOn(panel, "drive-runtime")).toBe(false)
  expect(ElMessage.warning).toHaveBeenCalled()
})

it("says that a change waits for the next start", async () => {
  machine.result = "restart_required"
  const panel = await open()
  expect(panel.find("[data-row-status]").exists()).toBe(false)
  await flip(panel, "drive-runtime")
  expect(panel.find("[data-row-status]").exists()).toBe(true)
  expect(ElMessage.success).not.toHaveBeenCalled()
})

it("offers nothing to change while the settings did not arrive, and asks again", async () => {
  machine.fails = true
  const panel = await open()
  expect(panel.text()).toContain("upstream boom")
  expect(at(panel, "drive-runtime").exists()).toBe(false)
  machine.fails = false
  await at(panel, "drive-again").trigger("click")
  await flushPromises()
  expect(at(panel, "drive-runtime").exists()).toBe(true)
})

it("names the kinds of KT in the language of the page, and others as they name themselves", async () => {
  useLocaleStore().setLocale("zh-CN")
  machine.settings.runtime.enabled = true
  machine.settings.registrations = { goal: { enabled: true, options: {} } }
  const text = (await open()).text()
  expect(text).toContain("custom of the server")
  expect(text).not.toContain("goal of the server")
})
