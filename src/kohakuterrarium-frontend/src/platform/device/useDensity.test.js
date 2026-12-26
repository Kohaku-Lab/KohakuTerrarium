import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { _resetDensityForTests, useDensity } from "./useDensity.js"
import { settingsAPI } from "@/platform/api/api"
import { _resetUIPrefsForTests, ensureUIPrefsLoaded, keepPrefsOn } from "@/platform/prefs/uiPrefs"

vi.mock("@/platform/api/api", () => ({
  settingsAPI: { getUIPrefs: vi.fn(), updateUIPrefs: vi.fn(async () => ({ values: {} })) },
}))

let storage

function setViewportWidth(w) {
  // jsdom keeps innerWidth writable; mutate then dispatch resize.
  window.innerWidth = w
  window.dispatchEvent(new Event("resize"))
}

beforeEach(() => {
  vi.useFakeTimers()
  keepPrefsOn(settingsAPI)
  settingsAPI.updateUIPrefs.mockClear()
  settingsAPI.getUIPrefs.mockResolvedValue({ values: {} })
  storage = new Map()
  vi.stubGlobal("localStorage", {
    getItem: (key) => (storage.has(key) ? storage.get(key) : null),
    setItem: (key, value) => storage.set(key, String(value)),
    removeItem: (key) => storage.delete(key),
    clear: () => storage.clear(),
  })
  _resetUIPrefsForTests()
  setViewportWidth(1400)
  _resetDensityForTests()
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  _resetUIPrefsForTests()
  setViewportWidth(1400)
  _resetDensityForTests()
})

describe("useDensity", () => {
  it("derives regular between 768px and 1280px", () => {
    setViewportWidth(1024)
    const { density, isRegular } = useDensity()
    expect(density.value).toBe("regular")
    expect(isRegular.value).toBe(true)
  })

  it("ignores invalid override values", () => {
    setViewportWidth(500)
    const { density, setOverride } = useDensity()
    setOverride("nonsense")
    expect(density.value).toBe("compact")
  })

  it("remembers a pin, also in the copy that the server keeps for the device", () => {
    setViewportWidth(500)
    useDensity().setOverride("regular")
    _resetDensityForTests()
    expect(useDensity().density.value).toBe("regular")
    vi.advanceTimersByTime(60000)
    expect(settingsAPI.updateUIPrefs.mock.calls).toEqual([[{ "kt.density.override": "regular" }]])
  })

  it("does not take over a pin another device stored on the server", async () => {
    settingsAPI.getUIPrefs.mockResolvedValue({ values: { "kt-density-override": "regular" } })
    await ensureUIPrefsLoaded()
    setViewportWidth(500)
    expect(useDensity().density.value).toBe("compact")
  })

  it("updates reactively on resize", () => {
    setViewportWidth(1400)
    const { density } = useDensity()
    expect(density.value).toBe("expansive")
    setViewportWidth(700)
    expect(density.value).toBe("compact")
  })
})
