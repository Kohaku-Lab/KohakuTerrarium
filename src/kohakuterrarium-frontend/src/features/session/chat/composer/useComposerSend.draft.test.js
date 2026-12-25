import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { computed, defineComponent, h, nextTick, ref } from "vue"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import { useChatStore } from "@/features/chat/store/chat"
import { draftKeyFor } from "@/features/chat/composer/drafts"
import { end, point, step } from "@/features/pointing/pointing"
import { useComposerSend } from "./useComposerSend"

let wrapper
let chat
let instance
let text
let placeholder
let composer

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
        composer = useComposerSend({ chat, tabKey: computed(() => chat.activeTab), instance })
        text = composer.inputText
        placeholder = composer.placeholder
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

it.each([
  ["at once when the session is open", "", ["hello"]],
  ["not when an older draft came back", "from yesterday", []],
])("sends what was sent off while the session was loading: %s", async (_, before, sent) => {
  if (before) localStorage.setItem(draftKeyFor("one", "root"), before)
  chat.awaitsFirstConnection = true
  vi.spyOn(chat, "send").mockResolvedValue(undefined)
  text.value = "hello"
  await composer.send()
  await open("one", "root")
  await new Promise((resolve) => setTimeout(resolve))
  expect(chat.send.mock.calls.map(([[part]]) => part.text)).toEqual(sent)
  expect(text.value).toBe(before ? "from yesterday\nhello" : "")
})

it("ends the step of a guide with what the user writes here, not with what came from another page", async () => {
  chat._ws = { readyState: WebSocket.OPEN, close() {} }
  vi.spyOn(chat, "send").mockResolvedValue(undefined)
  await open("one", "root")
  point([
    { control: "session.say", text: "write" },
    { control: "session.model", text: "model" },
  ])
  text.value = "from the start page"
  await composer.send({ handed: true })
  expect(chat.send).toHaveBeenCalledTimes(1)
  expect(step.value.text).toBe("write")
  text.value = "from here"
  await composer.send()
  expect(step.value.text).toBe("model")
  end()
})

it("says that the creature of the open conversation has left", async () => {
  await open("one", "claude")
  const [ada, claude] = [{ name: "ada" }, { name: "claude", guest: {} }]
  // Not known yet is not gone.
  instance.value = { id: "one", creatures: [ada] }
  await nextTick()
  expect(placeholder.value).toBe("Message ...")
  instance.value = { id: "one", creatures: [ada, claude] }
  await nextTick()
  expect(placeholder.value).toBe("Message claude")
  instance.value = { id: "one", creatures: [ada] }
  await nextTick()
  expect(placeholder.value).toBe("claude is no longer in this session")
  chat.activeTab = "ada"
  await nextTick()
  expect(placeholder.value).toBe("Message ...")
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

it("sends something beside the draft, which stays", async () => {
  await open("one", "root")
  text.value = "half a thought"
  const send = vi.spyOn(chat, "send").mockResolvedValue()
  chat._ws = { readyState: WebSocket.CLOSED, close() {} }
  await composer.sendBeside("Fix this.", [])
  expect(send).not.toHaveBeenCalled()
  chat._ws = { readyState: WebSocket.OPEN, close() {} }
  const part = { type: "file", file: { name: "a.py", content: "{}" } }
  await composer.sendBeside("Fix this.", [{ name: "a.py", kind: "pointing", existingPart: part }])
  expect(send).toHaveBeenCalledTimes(1)
  expect(send.mock.calls[0]).toEqual([
    [{ type: "text", text: "Fix this." }, part],
    { tab: "root", beside: true },
  ])
  expect(text.value).toBe("half a thought")
})

it("sends what was pressed, whatever the user does while it is made ready", async () => {
  chat._ws = { readyState: WebSocket.OPEN, close() {} }
  await open("one", "root")
  const said = vi.spyOn(chat, "send").mockResolvedValue()
  let ready
  vi.spyOn(chat, "prepareSlashSend").mockReturnValue(new Promise((done) => (ready = done)))
  text.value = "look at this"
  const sending = composer.send()
  text.value = "look at this and then"
  await open("one", "helper")
  text.value = "for helper"
  ready(null)
  await sending
  await nextTick()
  expect(said).toHaveBeenCalledTimes(1)
  expect(said.mock.calls[0][0]).toEqual([{ type: "text", text: "look at this" }])
  expect(said.mock.calls[0][1]).toMatchObject({ tab: "root" })
  expect(text.value).toBe("for helper")
  await open("one", "root")
  expect(text.value).toBe("and then")
})

it("adds a message that was taken back to the draft of its own conversation", async () => {
  await open("one", "root")
  text.value = "draft"
  composer.takeBack("root", "second")
  composer.takeBack("root", [{ type: "text", text: "third" }])
  expect(text.value).toBe("draft\nsecond\nthird")
  composer.takeBack("helper", "late")
  expect(text.value).toBe("draft\nsecond\nthird")
  await open("one", "helper")
  expect(text.value).toBe("late")
})
