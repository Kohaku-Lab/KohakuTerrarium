import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h, ref } from "vue"

import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { setAppMode, useAppMode } from "@/features/shell/rail/useAppMode"
import { goStudio, useStudioRoute } from "@/features/shell/rail/useOpenStudio"
import { useWindowBack } from "@/platform/navigation/windowBack"
import { _resetTouchHistoryForTests } from "@/platform/navigation/touchHistory"

import { useDesktopNav } from "./useDesktopNav"

const wait = (ms = 40) => new Promise((resolve) => setTimeout(resolve, ms))
const depth = () => window.history.state?.ktDepth || 0
const attach = (target) => ({ kind: "attach", id: `attach:${target}`, target })
const settings = { kind: "settings", id: "settings" }

let tabs
let wrapper
const dialog = ref(false)

function start() {
  wrapper = mount(
    defineComponent({
      setup() {
        useDesktopNav()
        useWindowBack(() => (dialog.value = false), dialog)
        return () => h("div")
      },
    }),
  )
}

async function open(...specs) {
  for (const spec of specs) {
    tabs.openTab(spec)
    await wait()
  }
}

async function go(by) {
  window.history.go(by)
  // One that lands where nothing is left goes back by itself, each way in two steps of jsdom.
  await wait(110)
  return tabs.activeId
}

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  setAppMode("terrarium")
  tabs = useTabsStore()
  dialog.value = false
  window.history.pushState({ start: true }, "")
  tabs.openTab({ kind: "dashboard", id: "dashboard" })
})
afterEach(async () => {
  wrapper?.unmount()
  await wait()
  _resetTouchHistoryForTests()
  vi.unstubAllGlobals()
  delete window.ktEditor
  delete window.__TAURI_INTERNALS__
})

describe("useDesktopNav", () => {
  it("goes back and forward in the order of opening, a page twice when opened twice", async () => {
    start()
    await open(attach("a"), settings, attach("a"))
    expect([await go(-1), await go(-1), await go(-1)]).toEqual([
      "settings",
      "attach:a",
      "dashboard",
    ])
    expect(depth()).toBe(0)
    expect([await go(1), await go(1)]).toEqual(["attach:a", "settings"])
    expect(await go(1)).toBe("attach:a")
    expect(await go(-3)).toBe("dashboard")
  })

  it("has the address of a pearl while that is shown, and not before or after", async () => {
    const pearl = { kind: "pearl", id: "pearl:s1/lead/w1" }
    const shown = () => window.location.search
    start()
    await open(settings, pearl)
    expect(shown()).toBe("?open=pearl/s1/lead/w1")
    await go(-1)
    expect([tabs.activeId, shown()]).toEqual(["settings", ""])
    await go(1)
    expect([tabs.activeId, shown()]).toEqual([pearl.id, "?open=pearl/s1/lead/w1"])
    tabs.closeTab(pearl.id)
    await wait()
    expect(shown()).toBe("")
  })

  it("opens another page where Forward led, as any site does", async () => {
    start()
    await open(attach("a"), attach("b"))
    await go(-1)
    await open(settings)
    await go(1)
    expect(tabs.activeId).toBe("settings")
    expect([await go(-1), await go(-1)]).toEqual(["attach:a", "dashboard"])
  })

  it("leaves out what was closed, before and after the page shown", async () => {
    start()
    await open(attach("a"), attach("b"), settings)
    tabs.closeTab("attach:b")
    await wait()
    expect(await go(-1)).toBe("attach:a")
    await go(1)
    expect(tabs.activeId).toBe("settings")
    await go(-1)
    tabs.closeTab("settings")
    await wait()
    expect(await go(1)).toBe("attach:a")
    expect(await go(-1)).toBe("dashboard")
  })

  it("makes no step of a dialog, and closes an open one before the page", async () => {
    start()
    await open(attach("a"))
    dialog.value = true
    await wait()
    dialog.value = false
    await wait()
    expect(depth()).toBe(1)
    dialog.value = true
    await wait()
    expect([await go(-1), dialog.value]).toEqual(["attach:a", false])
    expect([await go(1), dialog.value]).toEqual(["attach:a", false])
    expect(await go(-1)).toBe("dashboard")
  })

  it("makes no step of a look at the tab beside", async () => {
    start()
    await open(attach("a"), attach("b"))
    tabs.splitTabGroup(tabs.focusedGroupId, "horizontal", "after", "attach:b")
    await wait()
    const at = depth()
    tabs.activateTab("attach:a")
    await wait()
    tabs.activateTab("attach:b")
    await wait()
    expect(depth()).toBe(at)
  })

  it("leads into Studio, through its pages and out again", async () => {
    start()
    const { appMode } = useAppMode()
    const { route } = useStudioRoute()
    await open(attach("a"))
    setAppMode("studio")
    goStudio({ view: "overview" })
    await wait()
    goStudio({ view: "creature", name: "mika" })
    await wait()
    await go(-1)
    expect([appMode.value, route.value.view]).toEqual(["studio", "overview"])
    await go(-1)
    expect([appMode.value, tabs.activeId]).toEqual(["terrarium", "attach:a"])
    await go(2)
    expect([appMode.value, route.value.name]).toEqual(["studio", "mika"])
  })

  it("knows both ways after a reload", async () => {
    start()
    await open(attach("a"), settings)
    await go(-1)
    wrapper.unmount()
    _resetTouchHistoryForTests()
    // What another window of the page left as the last one.
    tabs.activateTab("dashboard")
    start()
    await wait()
    expect(tabs.activeId).toBe("attach:a")
    expect(await go(1)).toBe("settings")
    expect([await go(-1), await go(-1)]).toEqual(["attach:a", "dashboard"])
  })

  it("still leads back after a day of going between two sessions of which one is closed", async () => {
    start()
    await open(settings)
    for (let i = 0; i < 80; i += 1) {
      tabs.openTab(attach(i % 2 ? "b" : "a"))
      await wait(0)
    }
    tabs.closeTab("attach:b")
    await wait()
    expect(tabs.activeId).toBe("attach:a")
    for (let i = 0; i < 6 && tabs.activeId !== "settings"; i += 1) await go(-1)
    expect(tabs.activeId).toBe("settings")
    expect(await go(-1)).toBe("dashboard")
  })

  it("starts where a link led, not at the tab of last time", async () => {
    const activation = { hasBeenActive: false }
    vi.stubGlobal("navigator", { userActivation: activation })
    start()
    await open(settings)
    activation.hasBeenActive = true
    await open(attach("a"))
    expect(depth()).toBe(1)
    expect(await go(-1)).toBe("settings")
  })

  it.each([
    ["VS Code", () => (window.ktEditor = {})],
    ["the desktop app", () => (window.__TAURI_INTERNALS__ = { invoke: vi.fn() })],
  ])("keeps nothing in %s", async (_, host) => {
    host()
    start()
    const entries = window.history.length
    await open(attach("a"))
    dialog.value = true
    await wait()
    expect([window.history.length, window.history.state]).toEqual([entries, { start: true }])
  })
})
