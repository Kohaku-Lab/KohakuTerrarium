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
import { terrariumAPI } from "@/platform/api/api"
import { draftKeyFor } from "@/features/chat/composer/drafts"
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

it("keeps the id of what is sent again after no answer, and gives new text another", async () => {
  chat._instanceId = chat._instanceGraphId = "one"
  const post = vi.spyOn(terrariumAPI, "sendToChannel")
  const say = async (text, outcome) => {
    if (outcome) post.mockRejectedValueOnce(outcome)
    else post.mockResolvedValueOnce({ message_id: "m" })
    composer.inputText.value = text
    await composer.send()
    await flushPromises()
    return post.mock.lastCall.at(-1)
  }
  const lost = Object.assign(new Error("timeout"), { code: "ECONNABORTED" })
  const refused = Object.assign(new Error("no"), { response: { status: 409 } })

  const first = await say("hello", lost)
  expect(composer.inputText.value).toBe("hello")
  // What goes out beside the draft leaves it alone.
  post.mockResolvedValueOnce({ message_id: "m" })
  await chat.send("please stop", { tab: "ch:tasks", beside: true })
  expect(post.mock.lastCall.at(-1)).not.toBe(first)
  expect(await say("hello", lost)).toBe(first)
  expect(await say("hello")).toBe(first)
  // Said once more, on purpose.
  const second = await say("hello", lost)
  expect(second).not.toBe(first)
  // Emptied and written again.
  composer.inputText.value = ""
  await nextTick()
  const third = await say("hello", lost)
  expect(third).not.toBe(second)
  // Another text, and one that the server refused.
  const fourth = await say("hello all", refused)
  expect(fourth).not.toBe(third)
  expect(await say("hello all")).not.toBe(fourth)
})

it("keeps the id of an unanswered message when a later one arrives", async () => {
  chat._instanceId = chat._instanceGraphId = "one"
  const outcomes = []
  const post = vi
    .spyOn(terrariumAPI, "sendToChannel")
    .mockImplementation(() => new Promise((...outcome) => outcomes.push(outcome)))
  const say = async (text) => {
    composer.inputText.value = text
    await nextTick()
    const sending = composer.send()
    await flushPromises()
    return sending
  }
  const sending = [say("first"), null]
  await flushPromises()
  sending[1] = say("second")
  await flushPromises()
  outcomes[0][1](new Error("timeout"))
  await flushPromises()
  outcomes[1][0]({ message_id: "m" })
  await Promise.all(sending)
  expect(composer.inputText.value).toBe("first")
  void say("first")
  await flushPromises()
  const ids = post.mock.calls.map((call) => call.at(-1))
  expect(ids[2]).toBe(ids[0])
  expect(ids[1]).not.toBe(ids[0])
})
