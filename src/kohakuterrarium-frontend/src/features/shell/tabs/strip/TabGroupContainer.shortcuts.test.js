/** Ctrl and a digit choose a tab group only while the tabs are split; else the keys stay free for the page. */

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

function press(key) {
  const event = new KeyboardEvent("keydown", { key, ctrlKey: true, cancelable: true })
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
