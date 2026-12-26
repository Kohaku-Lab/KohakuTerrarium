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

import LogFilesGroup from "@/features/settings/storage/LogFilesGroup.vue"

const tell = async (kind, what = "changed") => {
  for (const one of [...watched]) if (one.kind === kind) one.watcher[what]()
  await flushPromises()
}

/** A page of the browser: its own modules, the storage of all pages. */
async function openPage() {
  vi.resetModules()
  const pinia = createPinia()
  setActivePinia(pinia)
  const [{ useFollowSettings }, theme, locale, prefs, api] = await Promise.all([
    import("@/features/settings/store/followSettings"),
    import("@/platform/prefs/theme"),
    import("@/platform/i18n/locale"),
    import("@/platform/prefs/uiPrefs"),
    import("@/platform/api/api"),
  ])
  prefs.keepPrefsOn(api.settingsAPI)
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
    // The page changes to a language once its words are there.
    await vi.waitFor(() => expect(page.locale.locale).toBe("ja"))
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

it("shows in the switch that messages no longer name the open file", async () => {
  const page = await openPage()
  const { tellsOpenFile } = await import("@/features/files/reference/tellsOpenFile")
  expect(tellsOpenFile.value).toBe(true)
  server.values = {
    "kt.workspace.tellOpenFile": "0",
    "kt.everywhere": { "kt.workspace.tellOpenFile": 5 },
  }
  await tell("prefs")
  expect(tellsOpenFile.value).toBe(false)
  page.close()
})

it("takes over in the desktop app what was set for it, once, and tells what it has", async () => {
  const app = { get_close_to_tray: false, get_autostart: false, get_summon_shortcut: null }
  const called = []
  vi.stubGlobal("pywebview", {
    api: {
      get_close_to_tray: async () => app.get_close_to_tray,
      set_close_to_tray: async (on) => {
        called.push(on)
        app.get_close_to_tray = on
        return true
      },
      get_autostart: async () => app.get_autostart,
      set_autostart: async () => false,
    },
  })
  // It was set while the app was closed.
  server.values = {
    "kt.desktop.closeToTray": true,
    "kt.desktop.autostart": true,
    "kt.everywhere": { "kt.desktop.closeToTray": 5, "kt.desktop.autostart": 5 },
  }
  const page = await openPage()
  await vi.waitFor(() => expect(called).toEqual([true]))
  await flushPromises()
  // The system refused the start at login: the server hears what is true.
  expect(page.prefs.getHybridPrefSync("kt.desktop.autostart")).toBe("false")
  app.get_close_to_tray = false
  page.close()
  const again = await openPage()
  await flushPromises()
  expect(called).toEqual([true])
  expect(again.prefs.getHybridPrefSync("kt.desktop.closeToTray")).toBe("false")
  again.close()
})
