/** The keys of the tab groups: split, close, go to another; the digits of a session stay its own. */

import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import TabGroupContainer from "./TabGroupContainer.vue"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { _resetUIPrefsForTests } from "@/platform/prefs/uiPrefs"

vi.mock("@/design/split/SplitTreeNode.vue", () => ({
  default: { name: "SplitTreeNode", render: () => null },
}))
vi.mock("@/features/shell/tabs/strip/TabGroup.vue", () => ({
  default: { name: "TabGroup", render: () => null },
}))

function press(key, more = {}) {
  const event = new KeyboardEvent("keydown", { key, ctrlKey: true, cancelable: true, ...more })
  window.dispatchEvent(event)
  return event.defaultPrevented
}

let wrapper
let tabs

beforeEach(() => {
  _resetUIPrefsForTests()
  setActivePinia(createPinia())
  tabs = useTabsStore()
  tabs.openTab({ kind: "dashboard", id: "dash", name: "Dashboard" })
  wrapper = mount(TabGroupContainer)
})

afterEach(() => wrapper.unmount())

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
