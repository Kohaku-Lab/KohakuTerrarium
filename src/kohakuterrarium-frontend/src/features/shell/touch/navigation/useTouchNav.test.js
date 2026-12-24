import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h, ref } from "vue"

import { backToAsker, connectModel } from "@/features/setup/state"
import { useBackClose } from "@/platform/navigation/useBackClose"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

import { _resetTouchHistoryForTests } from "@/platform/navigation/touchHistory"
import { useTouchNav } from "./useTouchNav"

const wait = (ms = 40) => new Promise((resolve) => setTimeout(resolve, ms))
const depth = () => window.history.state?.ktDepth || 0
const attach = (target) => ({ kind: "attach", id: `attach:${target}`, target })

let tabs
let wrapper
const sheet = ref(false)

function start() {
  wrapper = mount(
    defineComponent({
      setup() {
        useTouchNav()
        useBackClose(() => (sheet.value = false), sheet)
        return () => h("div")
      },
    }),
  )
}

async function open(spec) {
  tabs.openTab(spec)
  await wait()
}

async function back() {
  window.history.back()
  await wait()
}

beforeEach(async () => {
  setActivePinia(createPinia())
  tabs = useTabsStore()
  sheet.value = false
  window.history.pushState({ start: true }, "")
  tabs.openTab({ kind: "dashboard", id: "dashboard" })
})
afterEach(async () => {
  wrapper?.unmount()
  await wait()
  _resetTouchHistoryForTests()
  vi.unstubAllGlobals()
})

describe("useTouchNav", () => {
  it("goes back page by page to the Lab", async () => {
    start()
    await open({ kind: "saved-sessions", id: "saved-sessions" })
    await open(attach("a"))
    expect(depth()).toBe(2)
    await back()
    expect(tabs.activeId).toBe("saved-sessions")
    await back()
    expect(tabs.activeId).toBe("dashboard")
    expect(depth()).toBe(0)
  })

  it("goes back from where a model was asked for to what was behind it", async () => {
    start()
    const gem = { kind: "gem", id: "gem" }
    await open({ kind: "saved-sessions", id: "saved-sessions" })
    await open(gem)
    connectModel({ from: gem })
    await wait()
    expect(tabs.activeTab.kind).toBe("settings")
    expect(backToAsker()).toBe(true)
    await wait()
    expect(tabs.activeId).toBe("gem")
    await back()
    expect(tabs.activeId).toBe("saved-sessions")
  })

  it("adds no Back press for switching between sessions", async () => {
    start()
    await open(attach("a"))
    const entries = window.history.length
    for (const id of ["b", "c", "d"]) await open(attach(id))
    expect([depth(), window.history.length]).toEqual([1, entries])
    await back()
    expect(tabs.activeId).toBe("dashboard")
  })

  it("closes what lies on a page before leaving the page", async () => {
    start()
    await open(attach("a"))
    sheet.value = true
    await wait()
    expect(depth()).toBe(2)
    await back()
    expect([sheet.value, tabs.activeId]).toEqual([false, "attach:a"])
    await back()
    expect(tabs.activeId).toBe("dashboard")
  })

  it("leaves both at once when Back is pressed for two levels", async () => {
    start()
    await open(attach("a"))
    sheet.value = true
    await wait()
    window.history.go(-2)
    await wait()
    expect([sheet.value, tabs.activeId, depth()]).toEqual([false, "dashboard", 0])
  })

  it("gives the entry back when the page is left by a button", async () => {
    start()
    await open(attach("a"))
    await open({ kind: "dashboard", id: "dashboard" })
    expect(depth()).toBe(0)
  })

  it("forgets a page whose session was closed", async () => {
    start()
    await open({ kind: "saved-sessions", id: "saved-sessions" })
    await open(attach("a"))
    tabs.closeTab("saved-sessions")
    await wait()
    expect(depth()).toBe(1)
    await back()
    expect(tabs.activeId).toBe("dashboard")
  })

  it("keeps the pages behind across a reload", async () => {
    start()
    await open({ kind: "saved-sessions", id: "saved-sessions" })
    await open(attach("a"))
    sheet.value = true
    await wait()
    wrapper.unmount()
    _resetTouchHistoryForTests()
    sheet.value = false
    start()
    await wait()
    expect(depth()).toBe(2)
    await back()
    expect(tabs.activeId).toBe("saved-sessions")
  })

  // Chrome lets a page that was not touched yet add no entry that Back stops at.
  it.each([
    ["closes a window that a reload opened again", true, "attach:a"],
    ["leaves the page when the window did not come back", false, "dashboard"],
  ])("%s with the first Back, before any touch", async (_, comesBack, left) => {
    start()
    await open(attach("a"))
    sheet.value = true
    await wait()
    wrapper.unmount()
    _resetTouchHistoryForTests()
    sheet.value = false
    vi.stubGlobal("navigator", { userActivation: { hasBeenActive: false } })
    start()
    await wait()
    sheet.value = comesBack
    await wait()
    await back()
    await vi.waitFor(() => expect(depth()).toBe(comesBack ? 1 : 0))
    expect([sheet.value, tabs.activeId]).toEqual([false, left])
    await back()
    expect(tabs.activeId).toBe("dashboard")
  })

  it("waits for the first tap before giving a page opened from a link its parent", async () => {
    const activation = { hasBeenActive: false }
    vi.stubGlobal("navigator", { userActivation: activation })
    tabs.openTab(attach("a"))
    start()
    await wait()
    expect(depth()).toBe(0)
    activation.hasBeenActive = true
    window.dispatchEvent(new Event("touchend"))
    await wait()
    expect(depth()).toBe(1)
    await back()
    expect(tabs.activeId).toBe("dashboard")
  })

  it("takes its entries away with the phone shell", async () => {
    start()
    await open(attach("a"))
    wrapper.unmount()
    await wait()
    expect(depth()).toBe(0)
    expect(window.history.state).toEqual({ start: true })
    expect(tabs.activeId).toBe("attach:a")
  })
})
