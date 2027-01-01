/** KT tells by itself what is newer: a release, or the desktop app around it. */

import { flushPromises, mount } from "@vue/test-utils"
import { ElMessage } from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

const server = vi.hoisted(() => ({ newer: {}, channel: "stable" }))
vi.mock("@/features/update/appUpdateApi", () => ({
  appUpdateAPI: {
    getNewer: async () => server.newer,
    getSettings: async () => ({ channel: server.channel }),
  },
}))
const feed = vi.hoisted(() => ({ tell: {} }))
vi.mock("@/platform/ws/serverChanges/feed", () => ({
  watchKind: (kind, subscriber) => {
    feed.tell[kind] = subscriber
    return () => {}
  },
}))

import { useNewerAppStore } from "@/features/update/newerApp"
import { resetShellSettings } from "@/platform/desktop/useShellSettings"
import { useTabsStore } from "@/state/tabs/tabs"
import NewerAppLine from "./NewerAppLine.vue"

const OLD = { version: "2.2.7", release: "3.0.0", changed: "3.0.0" }
const CAN = { surface: "desktop", protocol: 1, shellUpdateInstall: true }
let line

/** The desktop shell around the page: what it can do, and its answers. A shell refuses a command it does not know. */
function shellThat(answers, can = CAN) {
  const shell = {
    get_desktop_capabilities: can,
    get_shell_settings: { updateChannel: "stable" },
    open_external: true,
    ...answers,
  }
  const invoke = vi.fn(async (name) => {
    if (!(name in shell)) throw new Error(`Command ${name} not found`)
    return shell[name]
  })
  window.__TAURI_INTERNALS__ = { invoke }
  return { shell, asked: (name) => invoke.mock.calls.filter(([one]) => one === name) }
}

async function open(props = {}) {
  line = mount(NewerAppLine, { props })
  await flushPromises()
  return { text: () => line.text(), press: (name) => part(name).trigger("click") }
}
const part = (name) => line.find(`[data-test=newer-app${name}]`)

beforeEach(() => {
  setActivePinia(createPinia())
  resetShellSettings()
  localStorage.clear()
  server.newer = { mode: "notify-on-launch", release: null, shell: null }
})
afterEach(() => {
  line.unmount()
  delete window.__TAURI_INTERNALS__
})

it("tells of a release until it is put off, and leads to where it is installed", async () => {
  server.newer.release = "3.0.1"
  const { text, press } = await open()
  expect(text()).toContain("3.0.1 is out")
  await press("-act")
  const tabs = useTabsStore().tabs
  expect(tabs.find((tab) => tab.kind === "settings").section).toBe("software")
  await press("-later")
  expect(part("").exists()).toBe(false)
  server.newer.release = "3.0.2"
  feed.tell.settings.changed()
  await flushPromises()
  expect(part("").exists()).toBe(true)
})

it("tells that the app of 2.2.7 is older than its release, and updates it", async () => {
  server.newer.shell = OLD
  const { shell, asked } = shellThat({
    check_shell_update: { available: true, version: "3.0.0" },
    install_shell_update: { error: "signed for version 2.9.9" },
  })
  const { text, press } = await open()
  expect(text()).toContain("still version 2.2.7")
  const failed = vi.spyOn(ElMessage, "error").mockReturnValue()
  await press("-act")
  await flushPromises()
  expect(asked("install_shell_update")).toHaveLength(1)
  expect(failed.mock.calls[0][0]).toContain("signed for version 2.9.9")
  // it did not work: from now on the way by hand
  await press("-act")
  expect(asked("open_external")[0][1].args[0]).toContain("/releases")
  // the page was loaded anew with the backend, and still says why
  shell.check_shell_update = { available: true, version: "3.0.0", failed: "the disk is full" }
  await useNewerAppStore().load()
  await flushPromises()
  expect(text()).toContain("the disk is full")
  shell.check_shell_update = { available: false }
  await useNewerAppStore().load()
  await flushPromises()
  expect(part("").exists()).toBe(false)
})

it("an app that was put off comes back when the app changes again, not with a release", async () => {
  server.newer.shell = OLD
  const { shell } = shellThat({ check_shell_update: { available: true, version: "3.0.0" } })
  const { press } = await open()
  await press("-later")
  const told = async (release, changed) => {
    server.newer.shell = { ...OLD, release, changed }
    shell.check_shell_update = { available: true, version: release }
    feed.tell.settings.changed()
    await flushPromises()
    return part("").exists()
  }
  expect(await told("3.0.1", "3.0.0")).toBe(false)
  expect(await told("3.0.2", "3.0.2")).toBe(true)
})

it.each([
  ["cannot replace itself", { available: true, version: "3.0.0" }, false],
  ["cannot ask", { available: false, error: "no network" }, true],
])("a shell that %s gets the download page", async (_, found, installs) => {
  server.newer.shell = OLD
  const can = { ...CAN, shellUpdateInstall: installs }
  const { asked } = shellThat({ check_shell_update: found }, can)
  const { press } = await open()
  await press("-act")
  expect(asked("open_external")).toHaveLength(1)
  expect(asked("install_shell_update")).toHaveLength(0)
})

const AUTO = "auto-on-launch"
it.each([
  ["fetched ahead", AUTO, { ready: true, version: "3.0.0" }, true, "3.0.0", false],
  ["put in already, in vain", AUTO, { ready: false, tried: true }, true, "", true],
  ["refused", AUTO, { ready: false, tried: true, error: "no space" }, true, "", true],
  ["held by a server that runs", AUTO, { ready: true, held: true }, true, "", true],
  ["without a network", AUTO, { ready: false, error: "offline" }, true, "", false],
  ["only told of", "notify-on-launch", { ready: false }, false, "", true],
  ["never looked for", "manual", { ready: false }, false, "", false],
])("the newer app is %s, as the user chose", async (_, mode, kept, wanted, ahead, told) => {
  server.newer = { mode, release: null, shell: OLD }
  const { asked } = shellThat(
    { keep_shell_update: kept, check_shell_update: { available: true, version: "3.0.0" } },
    { ...CAN, shellUpdateAhead: true },
  )
  await open()
  expect(asked("keep_shell_update").map(([, { args }]) => args)).toEqual([[wanted]])
  expect(useNewerAppStore().ahead).toBe(ahead)
  expect(part("").exists()).toBe(told)
  expect(told && part("").text().includes("Reason: ")).toBe(Boolean(told && kept.error))
})

it("an older shell gets the line also where updates come by themselves", async () => {
  server.newer = { mode: AUTO, release: null, shell: OLD }
  const { asked } = shellThat({ check_shell_update: { available: true, version: "3.0.0" } })
  await open()
  expect(asked("keep_shell_update")).toHaveLength(0)
  expect(part("-act").text()).toContain("Update and restart")
})

it("asked in the settings it answers in every mode, also what was put off", async () => {
  server.newer = { mode: "manual", release: "3.0.1", shell: OLD }
  shellThat({ check_shell_update: { available: true, version: "3.0.0" } })
  await open({ inSettings: true })
  expect(part("").exists()).toBe(false)
  await useNewerAppStore().load({ asked: true })
  await flushPromises()
  expect(part("").text()).toContain("2.2.7")
  expect(part("-later").exists()).toBe(false)
})
