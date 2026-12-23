import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

const { bridge } = vi.hoisted(() => ({
  bridge: {
    getShellSettings: vi.fn(),
    patchShellSettings: vi.fn(),
    desktopCapabilities: vi.fn(),
    setClosingQuestion: vi.fn(),
    onHostReady: (listener) => (listener(), () => {}),
  },
}))
vi.mock("@/platform/desktop/hostBridge", () => bridge)

import { startKeepingApp } from "@/features/gems/stay/keepApp"
import { useGemsStore } from "@/features/gems/store/gems"
import { gemRow } from "@/features/gems/testing"
import { resetShellSettings } from "@/platform/desktop/useShellSettings"
import { useHostsStore } from "@/platform/hosts/hosts"

let stored
let stop
const told = () => bridge.patchShellSettings.mock.calls.map(([patch]) => patch)
async function begin(settings) {
  stored = settings
  stop = startKeepingApp()
  await flushPromises()
}
async function list(...gems) {
  Object.assign(useGemsStore(), { gems, loaded: true })
  await flushPromises()
}

beforeEach(() => {
  setActivePinia(createPinia())
  resetShellSettings()
  vi.clearAllMocks()
  bridge.desktopCapabilities.mockResolvedValue({ surface: "desktop" })
  bridge.getShellSettings.mockImplementation(async () => stored)
  bridge.patchShellSettings.mockImplementation(async (patch) => (stored = { ...stored, ...patch }))
})

afterEach(() => stop())

it("tells the app once when the first Gem comes and once when the last one goes", async () => {
  await begin({ gemLives: false })
  await list()
  expect(told()).toEqual([])
  useGemsStore().put(gemRow())
  await flushPromises()
  await list(gemRow(), gemRow({ id: "opal" }))
  expect(told()).toEqual([{ gemLives: true }])
  await list()
  expect(told()).toEqual([{ gemLives: true }, { gemLives: false }])
})

it("forgets nothing before the list has come, and counts no Gem that lives in another KT", async () => {
  await begin({ gemLives: true })
  expect(told()).toEqual([])
  await list(gemRow({ state: "elsewhere" }))
  expect(told()).toEqual([{ gemLives: false }])
})

it("gives an app without a tray the question that is true while a Gem lives", async () => {
  bridge.desktopCapabilities.mockResolvedValue({ staysForGem: true })
  const asked = () => bridge.setClosingQuestion.mock.calls.map(([text]) => text)
  await begin(null)
  expect(asked()).toEqual([])
  await list(gemRow({ state: "elsewhere" }))
  useGemsStore().put(gemRow())
  await flushPromises()
  await list()
  expect(asked()).toEqual(["", expect.stringContaining("KT goes on without the window"), ""])
  useHostsStore().activeHostId = "far"
  await list(gemRow())
  expect(asked()).toHaveLength(3)
  expect(told()).toEqual([])
})

it("leaves the app alone for the Gems of another server, and an app that knows no Gems", async () => {
  const hosts = useHostsStore()
  hosts.activeHostId = "far"
  await begin({ gemLives: false })
  await list(gemRow())
  expect(told()).toEqual([])
  hosts.activeHostId = null
  stop()
  resetShellSettings()
  await begin({ closeToTray: false })
  await list(gemRow())
  expect(told()).toEqual([])
  expect(bridge.setClosingQuestion).not.toHaveBeenCalled()
})
