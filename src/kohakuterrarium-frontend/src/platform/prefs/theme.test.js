import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", () => ({
  settingsAPI: {
    updateUIPrefs: vi.fn().mockResolvedValue({ values: {} }),
    getUIPrefs: vi.fn().mockResolvedValue({ values: {} }),
  },
}))

import { settingsAPI } from "@/platform/api/api"
import { _resetUIPrefsForTests, ensureUIPrefsLoaded, keepPrefsOn } from "@/platform/prefs/uiPrefs"
import { DEFAULT_READING_SIZE, READING_SIZES, useThemeStore } from "./theme"

keepPrefsOn(settingsAPI)

const READING_SIZE_KEY = "kt-reading-size"

function createStorage() {
  const values = new Map()
  return {
    clear: () => values.clear(),
    getItem: (key) => values.get(key) ?? null,
    removeItem: (key) => values.delete(key),
    setItem: (key, value) => values.set(key, String(value)),
  }
}

describe("theme reading size", () => {
  beforeEach(() => {
    vi.useFakeTimers()
    _resetUIPrefsForTests()
    vi.clearAllMocks()
    settingsAPI.getUIPrefs.mockResolvedValue({ values: {} })
    settingsAPI.updateUIPrefs.mockImplementation(async (values) => ({ values }))
    Object.defineProperty(globalThis, "localStorage", {
      configurable: true,
      value: createStorage(),
    })
    window.matchMedia = vi.fn().mockReturnValue({ matches: false })
    setActivePinia(createPinia())
    localStorage.clear()
    document.documentElement.removeAttribute("data-reading-size")
    document.documentElement.style.zoom = ""
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it("defaults to the unchanged interface size and applies it independently from UI zoom", () => {
    const theme = useThemeStore()

    theme.init()
    theme.setDesktopZoom(1.25)

    expect(theme.readingSize).toBe(DEFAULT_READING_SIZE)
    expect(document.documentElement.dataset.readingSize).toBe(DEFAULT_READING_SIZE)
    expect(document.documentElement.style.zoom).toBe("1.25")
  })

  it.each(READING_SIZES)("persists and applies the %s reading size", (size) => {
    const theme = useThemeStore()

    theme.setReadingSize(size)

    expect(theme.readingSize).toBe(size)
    expect(document.documentElement.dataset.readingSize).toBe(size)
    expect(localStorage.getItem(READING_SIZE_KEY)).toBe(size)
  })

  it("falls back to the default for an unsupported stored reading size", () => {
    localStorage.setItem(READING_SIZE_KEY, "huge")

    const theme = useThemeStore()
    theme.init()

    expect(theme.readingSize).toBe(DEFAULT_READING_SIZE)
    expect(document.documentElement.dataset.readingSize).toBe(DEFAULT_READING_SIZE)
  })

  it("applies a backend reading size that arrives after the boot timeout", async () => {
    let resolvePrefs
    settingsAPI.getUIPrefs.mockImplementationOnce(
      () => new Promise((resolve) => (resolvePrefs = resolve)),
    )

    const boot = ensureUIPrefsLoaded({ timeoutMs: 2500 })
    await vi.advanceTimersByTimeAsync(2500)
    await boot

    const theme = useThemeStore()
    theme.init()
    resolvePrefs({ values: { [READING_SIZE_KEY]: "larger" } })
    await vi.runAllTimersAsync()

    expect(theme.readingSize).toBe("larger")
    expect(document.documentElement.dataset.readingSize).toBe("larger")
    expect(localStorage.getItem(READING_SIZE_KEY)).toBe("larger")
    expect(settingsAPI.updateUIPrefs).not.toHaveBeenCalledWith(
      expect.objectContaining({ [READING_SIZE_KEY]: DEFAULT_READING_SIZE }),
    )
  })

  it("keeps a user reading-size change made while backend preferences load", async () => {
    let resolvePrefs
    settingsAPI.getUIPrefs.mockImplementationOnce(
      () => new Promise((resolve) => (resolvePrefs = resolve)),
    )

    const boot = ensureUIPrefsLoaded({ timeoutMs: 2500 })
    await vi.advanceTimersByTimeAsync(2500)
    await boot

    const theme = useThemeStore()
    theme.init()
    theme.setReadingSize("smaller")
    resolvePrefs({ values: { [READING_SIZE_KEY]: "larger" } })
    await vi.runAllTimersAsync()

    expect(theme.readingSize).toBe("smaller")
    expect(document.documentElement.dataset.readingSize).toBe("smaller")
    expect(localStorage.getItem(READING_SIZE_KEY)).toBe("smaller")
    expect(settingsAPI.updateUIPrefs).toHaveBeenCalledWith(
      expect.objectContaining({ [READING_SIZE_KEY]: "smaller" }),
    )
  })

  it("reads the earlier scale's \"large\" as today's default size", () => {
    localStorage.setItem(READING_SIZE_KEY, "large")

    const theme = useThemeStore()
    theme.init()

    expect(theme.readingSize).toBe("default")
    expect(document.documentElement.dataset.readingSize).toBe("default")
  })

  it("shows the default for an unsupported reading size that arrives late", async () => {
    let resolvePrefs
    settingsAPI.getUIPrefs.mockImplementationOnce(
      () => new Promise((resolve) => (resolvePrefs = resolve)),
    )

    const boot = ensureUIPrefsLoaded({ timeoutMs: 2500 })
    await vi.advanceTimersByTimeAsync(2500)
    await boot

    const theme = useThemeStore()
    theme.init()
    resolvePrefs({ values: { [READING_SIZE_KEY]: "huge" } })
    await vi.runAllTimersAsync()

    expect(theme.readingSize).toBe(DEFAULT_READING_SIZE)
    expect(document.documentElement.dataset.readingSize).toBe(DEFAULT_READING_SIZE)
  })
})

describe("theme and the system setting", () => {
  let system

  beforeEach(() => {
    vi.useFakeTimers()
    _resetUIPrefsForTests()
    vi.clearAllMocks()
    settingsAPI.getUIPrefs.mockResolvedValue({ values: {} })
    settingsAPI.updateUIPrefs.mockImplementation(async (values) => ({ values }))
    Object.defineProperty(globalThis, "localStorage", {
      configurable: true,
      value: createStorage(),
    })
    const listeners = []
    system = {
      matches: true,
      addEventListener: (_name, fn) => listeners.push(fn),
      change(dark) {
        this.matches = dark
        listeners.forEach((fn) => fn({ matches: dark }))
      },
    }
    window.matchMedia = vi.fn(() => system)
    setActivePinia(createPinia())
  })

  afterEach(() => {
    vi.useRealTimers()
    document.documentElement.classList.remove("dark")
  })

  const isDark = () => document.documentElement.classList.contains("dark")
  // What the desktop app gives its window: a window that is told "light" makes the system light.
  const forWindow = () => document.documentElement.dataset.chosenTheme

  it("follows the system, now and when it changes, and stores no choice", () => {
    const theme = useThemeStore()
    theme.init()
    expect([theme.dark, isDark(), forWindow()]).toEqual([true, true, "system"])
    system.change(false)
    expect(forWindow()).toBe("system")
    expect([theme.dark, isDark()]).toEqual([false, false])
    expect(localStorage.getItem("theme")).toBeNull()
    vi.advanceTimersByTime(60000)
    const sent = settingsAPI.updateUIPrefs.mock.calls.flatMap(([values]) => Object.keys(values))
    expect(sent).not.toContain("theme")
  })

  it("keeps the user's own choice from then on", () => {
    const theme = useThemeStore()
    theme.init()
    theme.toggle()
    expect([isDark(), forWindow(), localStorage.getItem("theme")]).toEqual([
      false,
      "light",
      "light",
    ])
    system.change(false)
    system.change(true)
    expect(isDark()).toBe(false)

    setActivePinia(createPinia())
    useThemeStore().init()
    expect(isDark()).toBe(false)
  })

  it("goes back to the system's, and shows what another window has chosen", () => {
    const theme = useThemeStore()
    theme.init()
    theme.choose("light")
    theme.choose("system")
    expect([theme.dark, forWindow()]).toEqual([true, "system"])
    system.change(false)
    expect(theme.dark).toBe(false)

    localStorage.setItem("theme", "dark")
    window.dispatchEvent(new StorageEvent("storage", { key: "theme" }))
    expect([theme.choice, isDark()]).toEqual(["dark", true])
  })

  it("starts from a stored choice, not the system", () => {
    localStorage.setItem("theme", "dark")
    system.matches = false
    useThemeStore().init()
    expect(isDark()).toBe(true)
  })

  it("gives the server a copy of the theme chosen on a phone, and none before", async () => {
    const sent = () =>
      settingsAPI.updateUIPrefs.mock.calls.flatMap(([values]) => Object.keys(values))
    const theme = useThemeStore()
    theme.init()
    theme.setMobileMode(true)
    await vi.advanceTimersByTimeAsync(20000)
    expect(sent()).toEqual([])
    theme.toggle()
    await vi.advanceTimersByTimeAsync(20000)
    expect(sent()).toContain("theme")
  })
})
