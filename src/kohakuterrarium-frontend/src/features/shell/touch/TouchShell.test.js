import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { nextTick, ref } from "vue"

import { _resetShellKindForTests } from "@/platform/device/useShellKind"
import { _resetTouchHistoryForTests } from "@/platform/navigation/touchHistory"
import { useTabsStore } from "@/state/tabs/tabs"
import { setAppMode } from "@/state/tabs/useAppMode"
import { goStudio } from "@/features/studio/app/useOpenStudio"

import TouchShell from "./TouchShell.vue"
import { _resetWaitingForTests } from "@/features/waiting/useWaiting"

const isOpen = ref(false)
vi.mock("@/platform/device/useSoftKeyboard", () => ({ useSoftKeyboard: () => ({ isOpen }) }))

vi.mock("@/platform/api/api", () => ({ sessionAPI: { listOpen: vi.fn(async () => []) } }))

const stubs = { TabContent: true, StudioApp: true, StudioRailNav: true }
let wrapper

/** A finger is what a phone and a tablet are used with. */
const byFinger = () => vi.stubGlobal("matchMedia", () => ({ matches: true, addEventListener() {} }))

function start(width, height) {
  window.innerWidth = width
  window.innerHeight = height
  _resetShellKindForTests()
  wrapper = mount(TouchShell, { global: { stubs }, attachTo: document.body })
}
/** The screen is one for a finger. */
const byFinger = () => vi.stubGlobal("matchMedia", () => ({ matches: true, addEventListener() {} }))
const header = () => wrapper.find("[data-test=touch-header]")

beforeEach(() => {
  setActivePinia(createPinia())
  _resetWaitingForTests()
  isOpen.value = false
})
afterEach(async () => {
  wrapper.unmount()
  vi.unstubAllGlobals()
  setAppMode("terrarium")
  await new Promise((resolve) => setTimeout(resolve, 20))
  _resetTouchHistoryForTests()
  window.innerWidth = 1400
  window.innerHeight = 800
  _resetShellKindForTests()
})

it.each([
  ["on its side", 844, 390, false],
  ["upright", 390, 844, true],
])("with the keyboard up, a phone %s shows the header: %s", async (_name, width, height, shown) => {
  byFinger()
  useTabsStore().openTab({ kind: "settings", id: "settings" })
  start(width, height)
  expect(header().isVisible()).toBe(true)
  isOpen.value = true
  await nextTick()
  expect(header().isVisible()).toBe(shown)
})

it("lets Back leave the page it shows", async () => {
  start(390, 844)
  const tabs = useTabsStore()
  tabs.openTab({ kind: "dashboard", id: "dashboard" })
  tabs.openTab({ kind: "settings", id: "settings" })
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 20))
  window.history.back()
  await new Promise((resolve) => setTimeout(resolve, 40))
  expect(tabs.activeId).toBe("dashboard")
})

it("shows the main pages in a bar that a page on top and the keyboard take away", async () => {
  const tabs = useTabsStore()
  tabs.openTab({ kind: "dashboard", id: "dashboard" })
  start(390, 844)
  const nav = () => wrapper.find("[data-test=touch-nav]")
  await nav().find("[data-test=touch-nav-settings]").trigger("click")
  expect(tabs.activeId).toBe("settings")
  expect(wrapper.find("[data-test=touch-back]").exists()).toBe(false)
  isOpen.value = true
  await nextTick()
  expect(nav().isVisible()).toBe(false)
  isOpen.value = false
  tabs.openTab({ kind: "session-viewer", id: "session:nightly", name: "nightly" })
  await nextTick()
  expect(nav().exists()).toBe(false)
  expect(wrapper.find("[data-test=touch-title]").text()).toBe("nightly")
  await wrapper.find("[data-test=touch-back]").trigger("click")
  expect(tabs.activeId).toBe("settings")
})

it("goes to the Lab from the back button when no page lies behind", async () => {
  const tabs = useTabsStore()
  tabs.openTab({ kind: "graph", id: "graph" })
  start(390, 844)
  await flushPromises()
  await wrapper.find("[data-test=touch-back]").trigger("click")
  expect(tabs.activeId).toBe("dashboard")
})

/** A tablet: a finger on a screen wide enough for two columns, with `sessions` open and the last one shown. */
function startTablet(...sessions) {
  byFinger()
  const tabs = useTabsStore()
  tabs.openTab({ kind: "dashboard", id: "dashboard" })
  for (const id of sessions) tabs.openTab({ kind: "attach", id: `attach:${id}`, target: id })
  start(1180, 820)
  return tabs
}
const tap = (id) => wrapper.find(`[data-test=touch-nav-${id}]`).trigger("click")
const marked = () =>
  wrapper.find("[data-test=touch-nav] [aria-current=page]").attributes("data-test")
const listTitle = () => wrapper.find("[data-test=touch-list-header]").text()

describe("on a tablet", () => {
  it("has Studio in the bar, in front of the open session, and gives what is open there all of the screen", async () => {
    const tabs = startTablet("g1")
    const bar = () => wrapper.find("[data-test=touch-nav]").exists()
    await tap("studio")
    expect([marked(), listTitle()]).toEqual(["touch-nav-studio", "Studio"])
    await tap("dashboard")
    expect([marked(), tabs.activeId]).toEqual(["touch-nav-dashboard", "attach:g1"])
    await tap("studio")
    goStudio({ view: "creature", name: "tea" })
    await nextTick()
    expect([bar(), wrapper.find("[data-test=touch-list]").exists()]).toEqual([false, false])
    window.innerWidth = 390
    window.innerHeight = 844
    window.dispatchEvent(new Event("resize"))
    await nextTick()
    const shown = wrapper.find("[data-test=touch-main]").attributes("aria-label")
    expect([bar(), shown]).toEqual([false, "Studio"])
    goStudio({ view: "overview" })
    await nextTick()
    expect(marked()).toBe("touch-nav-studio")
  })

  it("keeps the session open on the right while the list on the left changes", async () => {
    const tabs = startTablet("g1", "g2")
    await tap("saved-sessions")
    expect(tabs.activeId).toBe("attach:g2")
    expect(listTitle()).toBe("History")
    expect(marked()).toBe("touch-nav-saved-sessions")
  })

  it("opens Settings on the right, and a tap on the list returns to the session", async () => {
    const tabs = startTablet("g1")
    await tap("settings")
    expect(tabs.activeId).toBe("settings")
    expect(marked()).toBe("touch-nav-settings")
    expect(wrapper.find("[data-test=touch-main] [data-test=touch-title]").text()).toBe("Settings")
    expect(wrapper.find("[data-test=touch-back]").exists()).toBe(false)
    await tap("dashboard")
    expect(tabs.activeId).toBe("attach:g1")
    expect(marked()).toBe("touch-nav-dashboard")
  })

  it("marks Pearls while one of them is open, whichever list is on the left", async () => {
    const tabs = startTablet("g1")
    await tap("saved-sessions")
    await tap("pearls")
    tabs.openTab({ kind: "pearl", id: "pearl:maker/pond/p1", target: "maker/pond/p1" })
    await nextTick()
    expect(marked()).toBe("touch-nav-pearls")
    expect(listTitle()).toBe("History")
  })

  it("asks to pick a session when only a list is open", async () => {
    startTablet()
    expect(wrapper.find("[data-test=touch-none]").exists()).toBe(true)
    await tap("settings")
    expect(wrapper.find("[data-test=touch-none]").exists()).toBe(false)
    await tap("saved-sessions")
    expect(wrapper.find("[data-test=touch-none]").exists()).toBe(true)
    expect(listTitle()).toBe("History")
  })

  it("lets pages over the session start beside the list, and no longer in one column", async () => {
    const width = () => document.documentElement.style.getPropertyValue("--kt-list-column")
    startTablet("g1")
    expect(width()).toContain("320px")
    window.innerWidth = 600
    window.dispatchEvent(new Event("resize"))
    await nextTick()
    expect(width()).toBe("0px")
    expect(wrapper.find("[data-test=touch-list]").exists()).toBe(false)
  })
})
