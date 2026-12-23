import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

const server = vi.hoisted(() => ({ values: {}, logs: 9, sent: [] }))
vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  settingsAPI: {
    getUIPrefs: async () => ({ values: { ...server.values } }),
    updateUIPrefs: async (values) => {
      server.sent.push(values)
      return { values }
    },
    getLogs: async () => ({ keep_days: server.logs }),
  },
}))
const watched = vi.hoisted(() => [])
vi.mock("@/platform/ws/serverChanges/feed", () => ({
  watchKind(kind, watcher) {
    const one = { kind, watcher }
    watched.push(one)
    return () => watched.splice(watched.indexOf(one), 1)
  },
}))

import LogFilesGroup from "@/features/settings/software/LogFilesGroup.vue"

const tell = async (kind, what = "changed") => {
  for (const one of [...watched]) if (one.kind === kind) one.watcher[what]()
  await flushPromises()
}

/** A page of the browser: its own modules, the storage of all pages. */
async function openPage() {
  vi.resetModules()
  const pinia = createPinia()
  setActivePinia(pinia)
  const [{ useFollowSettings }, theme, locale, prefs] = await Promise.all([
    import("@/features/settings/store/followSettings"),
    import("@/platform/theme/theme"),
    import("@/platform/i18n/locale"),
    import("@/platform/prefs/uiPrefs"),
  ])
  await prefs.ensureUIPrefsLoaded()
  const wrapper = mount(
    { setup: () => (useFollowSettings(), () => null) },
    { global: { plugins: [pinia] } },
  )
  const page = { theme: theme.useThemeStore(pinia), locale: locale.useLocaleStore(pinia), prefs }
  page.theme.init()
  page.locale.init()
  return { ...page, close: () => wrapper.unmount() }
}

beforeEach(() => {
  vi.stubGlobal("matchMedia", () => ({ matches: false, addEventListener() {} }))
  localStorage.clear()
  server.values = {}
  server.sent = []
})
afterEach(() => vi.unstubAllGlobals())

it("shows what a Gem set in every open page, and keeps what is chosen here afterwards", async () => {
  localStorage.setItem("theme", "light")
  const first = await openPage()
  const second = await openPage()
  expect([first.theme.dark, second.theme.dark]).toEqual([false, false])

  // What another browser chose for itself changes nothing here.
  server.values = { theme: "dark" }
  await tell("prefs")
  expect(first.theme.dark).toBe(false)

  server.values = {
    theme: "dark",
    "kt-locale": "ja",
    "kt-desktop-zoom": 1.2,
    "kt.everywhere": { theme: 100, "kt-locale": 100, "kt-desktop-zoom": 100 },
  }
  await tell("prefs")
  for (const page of [first, second]) {
    expect(page.theme.dark).toBe(true)
    expect(page.locale.locale).toBe("ja")
    expect(page.theme.desktopZoom).toBe(1.2)
  }

  // The user turns it back in one page: the same order is not taken twice.
  first.prefs.setHybridPref("theme", "light")
  first.theme.readAgain()
  await tell("prefs")
  expect(first.theme.dark).toBe(false)
  const third = await openPage()
  expect(third.theme.dark).toBe(false)

  // The Gem sets it once more, and a default (no value) back.
  server.values = {
    theme: "dark",
    "kt.everywhere": { theme: 200, "kt-locale": 200, "kt-desktop-zoom": 100 },
  }
  await tell("prefs")
  expect([first, second, third].map((page) => page.theme.dark)).toEqual([true, true, true])
  expect(localStorage.getItem("kt-locale")).not.toBe("ja")
  ;[first, second, third].forEach((page) => page.close())
  expect(watched).toEqual([])
})

it("reads an open panel again when somebody else saved the setting", async () => {
  setActivePinia(createPinia())
  const panel = mount(LogFilesGroup, {
    global: {
      stubs: { ElInputNumber: { props: ["modelValue"], template: "<b>{{ modelValue }}</b>" } },
    },
  })
  await flushPromises()
  const value = () => Number(panel.find("b").text())
  expect(value()).toBe(9)
  server.logs = 3
  await tell("settings", "watching")
  expect(value()).toBe(9)
  await tell("settings")
  expect(value()).toBe(3)
  // While nobody told it, something may have changed.
  server.logs = 5
  await tell("settings", "down")
  await tell("settings", "watching")
  expect(value()).toBe(5)
  panel.unmount()
  expect(watched).toEqual([])
})
