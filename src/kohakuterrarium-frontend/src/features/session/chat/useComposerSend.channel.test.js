import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"
import { computed, defineComponent, h, nextTick, reactive, ref } from "vue"

vi.mock("element-plus", async (importOriginal) => ({
  ...(await importOriginal()),
  ElMessage: { error: vi.fn(), warning: vi.fn(), success: vi.fn(), info: vi.fn() },
}))

import { ElMessage } from "element-plus"

import { useChatStore } from "@/features/chat/store/chat"
import { draftKeyFor } from "./drafts"
import { useComposerSend } from "./useComposerSend"

let chat
let composer
let answered
const answering = {
  of: (tab) => answered[tab] || null,
  set: (tab, row) => (answered[tab] = row),
  drop: (tab) => delete answered[tab],
}

beforeEach(async () => {
  localStorage.clear()
  vi.clearAllMocks()
  vi.spyOn(console, "error").mockImplementation(() => {})
  setActivePinia(createPinia())
  answered = reactive({})
  chat = useChatStore("channel-send")
  chat.activeTab = "ch:tasks"
  const instance = ref({ id: "one" })
  mount(
    defineComponent({
      setup() {
        composer = useComposerSend({
          chat,
          tabKey: computed(() => chat.activeTab),
          instance,
          answering,
        })
        return () => h("div")
      },
    }),
  )
  await nextTick()
})

it("sends a slash as text, with the message it answers, and forgets both", async () => {
  chat.send = vi.fn(async () => {})
  answering.set("ch:tasks", { id: "ch_1", message_id: "m1" })
  composer.inputText.value = "/compact please"
  await composer.send()
  expect(chat.send).toHaveBeenCalledTimes(1)
  const [body, options] = chat.send.mock.calls[0]
  expect(JSON.stringify(body)).toContain("/compact please")
  expect(options).toEqual({ tab: "ch:tasks", replyTo: "m1" })
  expect(composer.inputText.value).toBe("")
  expect(answering.of("ch:tasks")).toBe(null)
})

function failing() {
  let fail
  chat.send = vi.fn(() => new Promise((_, reject) => (fail = () => reject(new Error("disk full")))))
  answering.set("ch:tasks", { id: "ch_1", message_id: "m1" })
  composer.inputText.value = "first"
  const sending = composer.send()
  return async () => {
    fail()
    await sending
    await flushPromises()
  }
}

it("gives a message that did not go out back over what was typed since", async () => {
  const fail = failing()
  await flushPromises()
  expect(composer.inputText.value).toBe("")
  composer.inputText.value = "second"
  await fail()
  expect(composer.inputText.value).toBe("first\nsecond")
  expect(answering.of("ch:tasks").message_id).toBe("m1")
  expect(ElMessage.error).toHaveBeenCalledWith("Not sent: disk full")
})

it("gives it back to its channel when another one is open", async () => {
  const fail = failing()
  await flushPromises()
  chat.activeTab = "ch:other"
  await nextTick()
  await fail()
  expect(composer.inputText.value).toBe("")
  expect(localStorage.getItem(draftKeyFor("one", "ch:tasks"))).toBe("first")
  chat.activeTab = "ch:tasks"
  await nextTick()
  expect(composer.inputText.value).toBe("first")
})
