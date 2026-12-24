/** Who updates KT: the page itself, or the package manager that installed it. */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { expect, it, vi } from "vitest"

const server = vi.hoisted(() => ({ state: {} }))
vi.mock("@/platform/ws/serverChanges/feed", () => ({ watchKind: () => () => {} }))
vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  settingsAPI: { getLogs: async () => ({ keep_days: 9 }) },
  configAPI: { getDiagnostics: () => Promise.reject(new Error("none")) },
}))
vi.mock("@/features/shell/update/appUpdateApi", () => ({
  appUpdateAPI: {
    getState: async () => server.state,
    probeFeed: async () => ({ latest_version: "3.1.0", update_available: true }),
  },
}))

import SoftwareSection from "./SoftwareSection.vue"

const launcher = {
  active: { version: "3.0.0" },
  launcher_install: true,
  settings: { channel: "stable" },
}
const update = "sudo apt update && sudo apt install --only-upgrade kt"
const source = "sudo curl -o /etc/our.sources https://example.invalid"

it.each([
  ["the launcher", null, { button: true, command: false, source: false }],
  ["apt", { manager: "apt", update }, { button: false, command: true, source: false }],
  [
    "apt without our source",
    { manager: "apt", update, add_source: source },
    { button: false, command: true, source: true },
  ],
])("shows how %s gets the newer version", async (_, installed, shown) => {
  server.state = { ...launcher, package: installed }
  setActivePinia(createPinia())
  const stubs = ["ElInputNumber", "ElSelect", "ElSegmented", "ElSwitch"]
  const page = mount(SoftwareSection, { global: { stubs } })
  await flushPromises()
  expect(page.find("[data-status]").attributes("data-status")).toBe("available")
  expect(page.find("[data-action='update']").exists()).toBe(shown.button)
  expect(page.find("[data-place='updates']").exists()).toBe(shown.button)
  const command = page.find("[data-update-command] [data-test='command']")
  expect(command.exists() && command.text()).toBe(shown.command && update)
  const adding = page.find("[data-add-source] [data-test='command']")
  expect(adding.exists() && adding.text()).toBe(shown.source && source)
  page.unmount()
})
