import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { computed, defineComponent, h, nextTick, ref } from "vue"
import { afterEach, beforeEach, expect, it } from "vitest"

import { useChatStore } from "@/features/chat/store/chat"
import { draftKeyFor, useComposerSend } from "./useComposerSend"

let wrapper
let chat
let instance
let text

const saved = (session, tab) => localStorage.getItem(draftKeyFor(session, tab))
const open = async (session, tab) => {
  instance.value = session ? { id: session } : null
  chat.activeTab = tab
  await nextTick()
}

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  chat = useChatStore("draft-v2")
  chat.activeTab = null
  instance = ref(null)
  wrapper = mount(
    defineComponent({
      setup() {
        text = useComposerSend({ chat, tabKey: computed(() => chat.activeTab), instance }).inputText
        return () => h("div")
      },
    }),
  )
})
afterEach(() => wrapper.unmount())

it("keeps what was typed while the session was loading", async () => {
  text.value = "hel"
  await open("one", null)
  text.value += "lo"
  await nextTick()
  await open("one", "root")
  expect(text.value).toBe("hello")
  await nextTick()
  expect(saved("one", "root")).toBe("hello")
})

it("puts it under the draft that was saved before", async () => {
  localStorage.setItem(draftKeyFor("one", "root"), "from yesterday")
  await open("one", null)
  text.value = "hello"
  await open("one", "root")
  expect(text.value).toBe("from yesterday\nhello")
})

it("carries nothing from one conversation or session to another", async () => {
  await open("one", "root")
  text.value = "for root"
  await open("one", "helper")
  expect(text.value).toBe("")
  await open("one", null)
  expect(text.value).toBe("")
  text.value = "for one"
  await open("two", null)
  expect(text.value).toBe("")
  await open("two", "root")
  expect(text.value).toBe("")
  await open("one", "root")
  expect(text.value).toBe("for root")
})
