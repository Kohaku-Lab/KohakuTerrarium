/** Who updates KT: the page itself, or the package manager that installed it. */

import { flushPromises, mount } from "@vue/test-utils"
import { ElOption, ElSelect } from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { expect, it, vi } from "vitest"

const server = vi.hoisted(() => ({
  state: {},
  probe: {},
  saved: null,
  kind: "",
  version: "3.0.0",
  replaced: null,
  restarts: 0,
  probes: 0,
}))
vi.mock("@/platform/ws/serverChanges/feed", () => ({ watchKind: () => () => {} }))
vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  ownNodeAPI: {
    get: async () => ({ separate: false, state: "ready", replaced: server.replaced }),
  },
  settingsAPI: { getLogs: async () => ({ keep_days: 9 }) },
  configAPI: {
    getDiagnostics: async () => ({ install_kind: server.kind, version: server.version }),
  },
}))
vi.mock("@/features/update/appUpdateApi", () => ({
  appUpdateAPI: {
    getState: async () => server.state,
    async probeFeed() {
      server.probes += 1
      return server.probe
    },
    putSettings: async (body) => (server.saved = body),
    getNewer: async () => ({}),
    restart: async () => (server.restarts += 1),
    async rollback() {
      const [version, left] = ["2.2.7", server.state.active.version]
      server.state = { ...server.state, active: { version }, returns: server.oldApp && left }
      server.replaced = { version, harmed: false, restarts: true }
      return { ok: true, version }
    },
  },
}))

import SoftwareSection from "./SoftwareSection.vue"
import { useAuthStore } from "@/platform/hosts/auth"

const launcher = {
  active: { version: "3.0.0" },
  launcher_install: true,
  platform: "linux-x64",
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
  [
    "one with a name alone",
    { manager: "pacman", update: "" },
    { button: false, command: false, source: false, by: "managed by pacman" },
  ],
  [
    "one nobody named",
    { manager: "", update: "" },
    { button: false, command: false, source: false, by: "an external package manager" },
  ],
])("shows how %s gets the newer version", async (_, installed, shown) => {
  server.state = { ...launcher, package: installed }
  server.probe = { latest_version: "3.1.0", update_available: true }
  setActivePinia(createPinia())
  const stubs = ["ElInputNumber", "ElSelect", "ElSegmented", "ElSwitch"]
  const page = mount(SoftwareSection, { global: { stubs } })
  await flushPromises()
  expect(page.find("[data-status]").attributes("data-status")).toBe("available")
  expect(page.find("[data-action='update']").exists()).toBe(shown.button)
  expect(page.find("[data-test='update-channel']").exists()).toBe(shown.button)
  const command = page.find("[data-update-command] [data-test='command']")
  expect(command.exists() && command.text()).toBe(shown.command && update)
  if (shown.by) expect(page.find("[data-updated-by]").text()).toContain(shown.by)
  const adding = page.find("[data-add-source] [data-test='command']")
  expect(adding.exists() && adding.text()).toBe(shown.source && source)
  page.unmount()
})

it.each([
  ["3.0.0", "stable", "Stable"],
  ["3.0.0rc1", "beta", "Beta"],
])("names the channel that %s follows", async (version, followed, name) => {
  server.state = { ...launcher, active: { version }, followed_channel: followed, package: null }
  server.probe = { latest_version: version, update_available: false }
  setActivePinia(createPinia())
  const stubs = ["ElInputNumber", "ElSelect", "ElSegmented", "ElSwitch"]
  const page = mount(SoftwareSection, { global: { stubs } })
  await flushPromises()
  expect(page.find("[data-channel]").text()).toBe(name)
  // The newest of the candidates is none of the stable ones.
  const chosen = page.find("[data-place='updates']").text()
  expect(chosen.includes(`Latest ${version}`)).toBe(followed === "stable")
  expect(chosen.includes(`You run the beta ${version}`)).toBe(followed === "beta")
  page.unmount()
})

it("follows the stable versions as soon as they are chosen again", async () => {
  server.state = {
    ...launcher,
    followed_channel: "beta",
    package: null,
    settings: { channel: "beta" },
  }
  server.probe = { channel: "stable", latest_version: "3.0.0", update_available: false }
  setActivePinia(createPinia())
  const page = mount(SoftwareSection, { global: { stubs: ["ElInputNumber", "ElSelect"] } })
  await flushPromises()
  expect(page.find("[data-channel]").text()).toBe("Beta")
  const stable = page.findAll("[data-test='update-channel'] button")[0]
  await stable.trigger("click")
  await flushPromises()
  expect(page.find("[data-channel]").text()).toBe("Stable")
  page.unmount()
})

it.each([
  ["a checkout beside an installed app", { launcher_install: false }, "3.1.0.dev0"],
  ["the installed app", {}, "3.0.0"],
])("names the version that runs: %s", async (_, place, shown) => {
  server.state = { ...launcher, active: { version: "3.0.0", build_id: "b7" }, ...place }
  server.version = "3.1.0.dev0"
  setActivePinia(createPinia())
  const stubs = ["ElInputNumber", "ElSelect", "ElSegmented", "ElSwitch"]
  const page = mount(SoftwareSection, { global: { stubs } })
  await flushPromises()
  const card = page.find("[data-place='version']").text()
  expect(card).toContain(shown)
  expect(card.includes("b7")).toBe(shown === "3.0.0")
  page.unmount()
  server.version = "3.0.0"
})

it("sends to the website when only a new installation brings the newest version", async () => {
  const site = "https://example.invalid"
  server.state = { ...launcher, package: null }
  server.probe = { latest_version: "3.0.0", update_available: false, reinstall: "3.5.0", site }
  setActivePinia(createPinia())
  const stubs = ["ElInputNumber", "ElSelect", "ElSegmented", "ElSwitch"]
  const page = mount(SoftwareSection, { global: { stubs } })
  await flushPromises()
  expect(page.find("[data-status]").attributes("data-status")).toBe("reinstall")
  expect(page.find("[data-status]").text()).toContain("3.5.0")
  expect(page.find("[data-reinstall] a").attributes("href")).toBe(site)
  expect(page.find("[data-action='update']").exists()).toBe(false)
  page.unmount()
})

it.each([
  ["the desktop app", { launcher_install: true }, 3],
  ["a KT from pip", { launcher_install: false }, 2],
])("%s looks for nothing by itself once that is chosen", async (_, install, choices) => {
  const settings = { update: { mode: "notify-on-launch", "check-cache-hours": 24 } }
  server.state = { ...launcher, package: null, settings, ...install }
  setActivePinia(createPinia())
  const open = async () => {
    server.probes = 0
    const page = mount(SoftwareSection, { global: { components: { ElOption, ElSelect } } })
    await flushPromises()
    return page
  }
  const both = ["new versions", "packages"]
  const page = await open()
  const mode = page
    .findAllComponents(ElSelect)
    .find((one) => one.attributes("data-test") === "update-mode")
  expect(mode.findAllComponents(ElOption)).toHaveLength(choices)
  server.probes = 0
  mode.vm.$emit("change", "manual")
  await flushPromises()
  expect(server.saved.update.mode).toBe("manual")
  for (const word of both) expect(page.find("[data-place='updates']").text()).toContain(word)
  page.unmount()
  server.state.settings = server.saved
  const again = await open()
  expect(server.probes).toBe(0)
  again.unmount()
})

it("keeps as many older versions as chosen, whatever else is changed after that", async () => {
  const settings = { update: { mode: "manual", "check-cache-hours": 12, "keep-versions": 4 } }
  server.state = { ...launcher, package: null, settings }
  setActivePinia(createPinia())
  const components = { ElOption, ElSelect }
  const page = mount(SoftwareSection, { global: { components } })
  await flushPromises()
  const choose = async (name, value) => {
    const selects = page.findAllComponents(ElSelect)
    selects.find((one) => one.attributes("data-test") === name).vm.$emit("change", value)
    await flushPromises()
  }
  await choose("update-mode", "notify-on-launch")
  expect(server.saved.update).toEqual({ ...settings.update, mode: "notify-on-launch" })
  await choose("update-keep", 2)
  expect(server.saved.update["keep-versions"]).toBe(2)
  page.unmount()
})

it.each([
  [true, 2],
  [true, 0],
  [false, 0],
])(
  "says beside going back what the older version does not see (%s) or limit (%s)",
  async (older_sessions, unlimited_accounts) => {
    const older = { version: "2.2.7", older_sessions, unlimited_accounts }
    const installed = [{ version: "3.0.0" }, older]
    server.state = { ...launcher, package: null, installed }
    setActivePinia(createPinia())
    const stubs = ["ElInputNumber", "ElSelect", "ElSegmented", "ElSwitch"]
    const page = mount(SoftwareSection, { global: { stubs } })
    await flushPromises()
    expect(page.find("[data-action='rollback']").text()).toContain("2.2.7")
    expect(page.find("[data-older-sessions]").exists()).toBe(older_sessions)
    const accounts = page.find("[data-unlimited-accounts]")
    expect(accounts.exists() && accounts.text().includes("2 accounts")).toBe(unlimited_accounts > 0)
    page.unmount()
  },
)

it("says in a container that the image is what gets newer", async () => {
  server.state = { ...launcher, launcher_install: false, container: true }
  setActivePinia(createPinia())
  const page = mount(SoftwareSection)
  await flushPromises()
  expect(page.find("[data-status]").attributes("data-status")).toBe("container")
  expect(page.find("[data-status]").text()).toContain("new image")
  expect(page.find("[data-test='update-channel']").exists()).toBe(false)
  page.unmount()
})

it("shows somebody who may not update it the version alone", async () => {
  server.state = { active: { version: "3.0.0" }, launcher_install: false }
  setActivePinia(createPinia())
  useAuthStore().$patch({
    capabilitiesByHost: { _same_origin: { multi_user: { enabled: true } } },
    sameOriginUser: { id: 2, username: "tom", role: "user" },
  })
  const page = mount(SoftwareSection)
  await flushPromises()
  expect(page.text()).toContain("3.0.0")
  for (const part of ["[data-status]", "[data-package]", "[data-place='details']"])
    expect(page.find(part).exists()).toBe(false)
  page.unmount()
})

it("shows the programs of others in the app of a phone, and names no command to update it", async () => {
  server.state = {}
  server.kind = "phone"
  const programs = [{ name: "bash", version: "5.3", licence: "GPL-3.0-or-later", text: "GNU" }]
  window.KohakuBridge = { place: () => "{}", licences: () => JSON.stringify(programs) }
  setActivePinia(createPinia())
  const stubs = ["ElInputNumber", "ElSelect", "ElSegmented", "ElSwitch"]
  const page = mount(SoftwareSection, { global: { stubs } })
  await flushPromises()
  expect(page.find("[data-status]").text()).not.toContain("pip")
  expect(page.find("[data-test='phone-programs']").text()).toContain("bash")
  page.unmount()
  delete window.KohakuBridge
})

it.each([
  ["an old desktop app that installs by itself", true, "auto-on-launch", true],
  ["an old desktop app that only tells", true, "notify-on-launch", false],
  ["any other KT that installs by itself", false, "auto-on-launch", false],
])("goes back and says until the restart what is due: %s", async (_, oldApp, mode, returns) => {
  const installed = [{ version: "3.0.0" }, { version: "2.2.7" }]
  const settings = { channel: "stable", update: { mode } }
  Object.assign(server, { oldApp, replaced: null, restarts: 0 })
  server.state = { ...launcher, package: null, installed, settings }
  server.probe = { latest_version: "3.0.0", update_available: false }
  setActivePinia(createPinia())
  const stubs = ["ElInputNumber", "ElSelect", "ElSegmented", "ElSwitch"]
  let page = mount(SoftwareSection, { global: { stubs } })
  await flushPromises()
  expect([
    page.find("[data-returns]").exists(),
    page.find("[data-action='restart']").exists(),
  ]).toEqual([false, false])

  await page.get("[data-action='rollback']").trigger("click")
  await flushPromises()
  page.unmount()
  page = mount(SoftwareSection, { global: { stubs } })
  await flushPromises()
  expect(page.get("[data-version]").text()).toBe("3.0.0")
  expect(page.get("[data-status]").text()).toContain("2.2.7")
  expect(page.get("[data-action='rollback']").text()).toContain("3.0.0")
  expect(page.find("[data-returns]").exists()).toBe(returns)
  if (returns) {
    expect(page.get("[data-returns]").text()).toContain("3.0.0")
    await page.get("[data-action='notify']").trigger("click")
    await flushPromises()
    expect(server.saved.update.mode).toBe("notify-on-launch")
    expect(page.find("[data-returns]").exists()).toBe(false)
  }
  await page.get("[data-action='restart']").trigger("click")
  expect(server.restarts).toBe(1)
  page.unmount()
  Object.assign(server, { oldApp: false, replaced: null })
})
