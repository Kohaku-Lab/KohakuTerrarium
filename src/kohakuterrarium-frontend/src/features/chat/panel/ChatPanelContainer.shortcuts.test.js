/** Ctrl and a digit choose a chat group only while the chat is split; else the keys stay free for the page. */

import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import ChatPanelContainer from "./ChatPanelContainer.vue"
import { useChatStore } from "@/features/chat/store/chat"
import { _resetUIPrefsForTests } from "@/platform/prefs/uiPrefs"

vi.mock("@/features/chat/panel/ChatGroupNode.vue", () => ({
  default: { name: "ChatGroupNode", render: () => null },
}))

function press(key) {
  const event = new KeyboardEvent("keydown", { key, ctrlKey: true, cancelable: true })
  window.dispatchEvent(event)
  return event.defaultPrevented
}

let wrapper
let chat

beforeEach(() => {
  _resetUIPrefsForTests()
  setActivePinia(createPinia())
  wrapper = mount(ChatPanelContainer, { props: { instance: { id: "graph_1" } } })
  chat = useChatStore("graph_1")
})

afterEach(() => wrapper.unmount())

it("leaves the keys alone with a single group", () => {
  expect(press("1")).toBe(false)
})

it("focuses the group of the digit once split, and leaves a digit without a group alone", () => {
  const first = chat.focusedGroupId
  chat.splitGroup(first, "horizontal", "after", null)
  const second = Object.keys(chat.groups).find((id) => id !== first)
  chat.setFocusedGroup(first)

  expect(press("2")).toBe(true)
  expect(chat.focusedGroupId).toBe(second)
  expect(press("4")).toBe(false)
  expect(chat.focusedGroupId).toBe(second)
})
