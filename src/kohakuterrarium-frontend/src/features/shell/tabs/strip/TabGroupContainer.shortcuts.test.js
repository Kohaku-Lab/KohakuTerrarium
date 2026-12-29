/** The keys of the tab groups: split, close, go to another; the digits of a session stay its own. */

import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import TabGroupContainer from "./TabGroupContainer.vue"
import { useTabsStore } from "@/state/tabs/tabs"
import { _resetUIPrefsForTests } from "@/platform/prefs/uiPrefs"

vi.mock("@/design/split/SplitTreeNode.vue", () => ({
  default: { name: "SplitTreeNode", render: () => null },
}))
vi.mock("@/features/shell/tabs/strip/TabGroup.vue", () => ({
  default: { name: "TabGroup", render: () => null },
}))

function press(key, more = {}, target = window) {
  const init = { key, ctrlKey: true, cancelable: true, bubbles: true, ...more }
  const event = new KeyboardEvent("keydown", init)
  target.dispatchEvent(event)
  return event.defaultPrevented
}

let wrapper
let tabs

beforeEach(() => {
  _resetUIPrefsForTests()
  setActivePinia(createPinia())
  tabs = useTabsStore()
  tabs.openTab({ kind: "dashboard", id: "dashboard", name: "Dashboard" })
  wrapper = mount(TabGroupContainer)
})

afterEach(() => {
  wrapper.unmount()
  document.body.replaceChildren()
  vi.unstubAllGlobals()
})

it("leaves the keys alone with one tab group", () => {
  expect(press("1")).toBe(false)
})

it("focuses the group of the digit once the tabs are split", () => {
  tabs.openTab({ kind: "dashboard", id: "dash2", name: "Two" })
  tabs.splitTabGroup(tabs.focusedGroupId, "horizontal", "after", "dash2", tabs.focusedGroupId)
  const [first, second] = tabs.groupOrder()
  tabs.setFocusedGroup(first)

  expect(press("2")).toBe(true)
  expect(tabs.focusedGroupId).toBe(second)
})

it("splits, walks and closes the groups while a session has the focus", () => {
  tabs.openTab({ kind: "attach", id: "s1", target: "g1", name: "Session" })
  expect(press("\\")).toBe(true)
  const [first, second] = tabs.groupOrder()
  expect(tabs.groupActiveTab(second)?.id).toBe("s1")

  tabs.setFocusedGroup(second)
  expect(press("1")).toBe(false)
  expect(press("Tab")).toBe(true)
  expect(tabs.focusedGroupId).toBe(first)

  tabs.setFocusedGroup(second)
  expect(press("W", { shiftKey: true })).toBe(true)
  expect(tabs.groupCount).toBe(1)
})

it("closes the active tab with Ctrl+W in a window of KT's own, and leaves the key to others", () => {
  const open = () => Object.keys(tabs.byId).sort()
  const session = (id) => tabs.openTab({ kind: "attach", id, target: id, name: id })
  const field = (html) => {
    document.body.insertAdjacentHTML("beforeend", html)
    return document.body.lastElementChild
  }
  session("s1")
  session("s2")
  // A tab of a browser belongs to the browser.
  expect(press("w")).toBe(false)
  expect(open()).toEqual(["dashboard", "s1", "s2"])

  vi.stubGlobal("matchMedia", (query) => ({ matches: query.includes("standalone") }))
  // A shell deletes a word with it; an editor may have a use for it.
  expect(press("w", {}, field('<div class="xterm"><i></i></div>').firstChild)).toBe(false)
  const editor = field("<textarea></textarea>")
  editor.addEventListener("keydown", (event) => event.preventDefault(), { once: true })
  press("w", {}, editor)
  expect(open()).toEqual(["dashboard", "s1", "s2"])

  // From the message field as well, one at a time, and a group goes with its last tab.
  tabs.splitTabGroup(tabs.focusedGroupId, "horizontal", "after", "s2", tabs.focusedGroupId)
  expect(press("w", {}, editor)).toBe(true)
  expect(open()).toEqual(["dashboard", "s1"])
  expect(tabs.groupCount).toBe(1)
  expect(press("w", { repeat: true })).toBe(true)
  expect(open()).toEqual(["dashboard", "s1"])

  // The Lab stays; with nothing beside it the key is the system's.
  tabs.activateTab("dashboard")
  expect(press("w")).toBe(true)
  expect(open()).toEqual(["dashboard", "s1"])
  tabs.activateTab("s1")
  expect(press("w")).toBe(true)
  expect(press("w")).toBe(false)
  expect(open()).toEqual(["dashboard"])
})
