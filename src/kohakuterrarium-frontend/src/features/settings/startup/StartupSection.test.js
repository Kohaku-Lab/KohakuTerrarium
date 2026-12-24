import { flushPromises, mount } from "@vue/test-utils"
import ElementPlus, { ElMessage } from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

const { http, desktop, changed } = vi.hoisted(() => ({
  changed: {},
  http: { get: vi.fn(), put: vi.fn() },
  desktop: { is: false },
}))
vi.mock("@/platform/api/api", () => ({ default: http, configAPI: {}, settingsAPI: {} }))
vi.mock("@/platform/desktop/hostBridge", async (original) => ({
  ...(await original()),
  hasDesktopHost: () => desktop.is,
}))

vi.mock("@/platform/ws/serverChanges/useServerChanged", () => ({
  useServerChanged: (kinds, reload) => kinds.forEach((kind) => (changed[kind] = reload)),
}))

import { registerBuiltinSettingsSections } from "@/features/settings/builtinSections"
import StartupSection from "@/features/settings/startup/StartupSection.vue"
import { useServerStartStore } from "@/features/settings/startup/serverStart"
import { visibleSettingsSections } from "@/features/settings/store/settingsSectionRegistry"
import { useHostsStore } from "@/platform/hosts/hosts"
import "@/platform/i18n/settingsTexts"

const OFF = {
  supported: true,
  on: false,
  gone: "",
  to_outlive_logout: "",
  can_switch: true,
  computer: "",
}
let wrapper
const offered = () => visibleSettingsSections().some((section) => section.id === "startup")
const part = (name) => wrapper.find(`[data-test="${name}"]`)

async function open(state) {
  http.get.mockResolvedValue({ data: state })
  useServerStartStore().follow()
  await flushPromises()
  wrapper = mount(StartupSection, { global: { plugins: [ElementPlus] } })
}

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  desktop.is = false
  http.get.mockReset()
  http.put.mockReset()
  registerBuiltinSettingsSections()
})
afterEach(() => wrapper?.unmount())

it("switches it at the computer and says what Linux needs besides", async () => {
  await open(OFF)
  expect(offered()).toBe(true)
  expect(part("server-at-login").classes()).not.toContain("is-checked")
  const command = "loginctl enable-linger me"
  http.put.mockResolvedValue({ data: { ...OFF, on: true, to_outlive_logout: command } })
  await part("server-at-login").trigger("click")
  await flushPromises()
  expect(http.put).toHaveBeenCalledWith("/app/at-login", { on: true })
  expect(part("server-at-login").classes()).toContain("is-checked")
  expect(part("outlive-logout").text()).toContain(command)
})

it("stays as it was when it could not be switched", async () => {
  await open(OFF)
  const told = vi.spyOn(ElMessage, "error").mockImplementation(() => {})
  http.put.mockRejectedValue({ response: { data: { detail: "no room" } } })
  await part("server-at-login").trigger("click")
  await flushPromises()
  expect(told).toHaveBeenCalledWith("no room")
  expect(part("server-at-login").classes()).not.toContain("is-checked")
})

it("names the computer of KT where the page is on another one", async () => {
  await open({ ...OFF, computer: "tower" })
  expect(wrapper.text()).toContain("KT on tower starts when its user logs in there")
  expect(part("server-at-login").exists()).toBe(true)
})

it("follows when a Gem or another page switches it", async () => {
  await open(OFF)
  http.get.mockResolvedValue({ data: { ...OFF, on: true } })
  changed.settings()
  await flushPromises()
  expect(part("server-at-login").classes()).toContain("is-checked")
})

it.each([true, false])("shows an ordinary account the state alone (on: %s)", async (on) => {
  await open({ ...OFF, on, can_switch: false })
  expect(part("server-at-login").exists()).toBe(false)
  expect(part("server-at-login-state").text()).toBe(on ? "On" : "Off")
})

it("is no section of the desktop app, nor of a server without such a start", async () => {
  await open(OFF)
  desktop.is = true
  setActivePinia(createPinia())
  await open(OFF)
  expect(offered()).toBe(false)
  desktop.is = false
  // An older server answers with its page.
  for (const answer of [{ ...OFF, supported: false }, "<!doctype html>"]) {
    setActivePinia(createPinia())
    await open(answer)
    expect(offered()).toBe(false)
  }
})

it("asks again when the page goes to another server", async () => {
  await open({ ...OFF, on: true })
  let answer
  http.get.mockReturnValue(new Promise((resolve) => (answer = resolve)))
  const hosts = useHostsStore()
  hosts.activeHostId = "other"
  await flushPromises()
  expect(offered()).toBe(false)
  answer({ data: OFF })
  await flushPromises()
  expect(useServerStartStore().state.on).toBe(false)
  expect(offered()).toBe(true)
})
