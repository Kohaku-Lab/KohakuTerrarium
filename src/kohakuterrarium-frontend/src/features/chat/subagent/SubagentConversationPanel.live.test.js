/** A sub-agent that runs: read again and again, one read at a time, and written to. */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import SubagentConversationPanel from "./SubagentConversationPanel.vue"
import { terrariumAPI } from "@/platform/api/api"

const MARKDOWN = { props: ["content"], template: "<div>{{ content }}</div>" }

let wrapper, reads, send
beforeEach(() => {
  setActivePinia(createPinia())
  vi.useFakeTimers()
  reads = []
  vi.spyOn(terrariumAPI, "getSubagentConversation").mockImplementation(
    (_session, _parent, { jobId }) =>
      new Promise((resolve) =>
        reads.push({
          jobId,
          answer: async (text, can_receive = true) => {
            resolve({ can_receive, messages: [{ role: "assistant", content: text }] })
            await flushPromises()
          },
        }),
      ),
  )
  send = vi.spyOn(terrariumAPI, "sendSubagentMessage").mockResolvedValue({ status: "sent" })
  const at = { sessionId: "s", parent: "root", name: "explore", live: true, status: "running" }
  const global = { stubs: { MarkdownRenderer: MARKDOWN, ToolCallBlock: true } }
  wrapper = mount(SubagentConversationPanel, { props: { ...at, jobId: "a" }, global })
})
afterEach(() => {
  wrapper.unmount()
  vi.useRealTimers()
  vi.restoreAllMocks()
})

const wait = async (ms) => {
  vi.advanceTimersByTime(ms)
  await flushPromises()
}
const field = () => wrapper.find("textarea")
const button = () => wrapper.findAll("button").find((one) => one.text().includes("Send"))
async function write(text) {
  await field().setValue(text)
  await button().trigger("click")
  await flushPromises()
}

it("can be written to once it takes messages, and is not read after it is closed", async () => {
  await reads[0].answer("one", false)
  expect(field().exists()).toBe(false)
  // However long an answer takes, no second read is sent beside it.
  await wait(4500)
  expect(reads).toHaveLength(2)
  await reads[1].answer("two")
  expect(field().exists()).toBe(true)
  await wait(1500)
  expect(reads).toHaveLength(3)
  await reads[2].answer("three")
  wrapper.unmount()
  await wait(6000)
  expect(reads).toHaveLength(3)
})

it("sends a message once, and reads once after it", async () => {
  let sent
  send.mockReturnValueOnce(new Promise((resolve) => (sent = resolve)))
  await reads[0].answer("one")
  await write("ping")
  await field().trigger("keydown", { key: "Enter" })
  expect(send.mock.calls).toEqual([["s", "root", "explore", "ping", "a"]])
  expect(reads).toHaveLength(1)
  sent({ status: "sent" })
  await flushPromises()
  expect(reads).toHaveLength(2)
  expect(field().element.value).toBe("")
})

/** A message is sent while a read of the poll has no answer yet. */
async function writeDuringRead() {
  await reads[0].answer("one")
  await wait(1500)
  await write("ping")
  expect(reads).toHaveLength(2)
}

it("reads after a message once the read under way is done", async () => {
  await writeDuringRead()
  await reads[1].answer("two")
  expect(reads).toHaveLength(3)
})

it("reads another one at once, and the read of the first is not repeated", async () => {
  await writeDuringRead()
  await wrapper.setProps({ jobId: "b" })
  await flushPromises()
  expect(reads.map((one) => one.jobId)).toEqual(["a", "a", "b"])
  await reads[2].answer("of b")
  await reads[1].answer("of a")
  expect(reads).toHaveLength(3)
  expect(wrapper.text()).toContain("of b")
  expect(wrapper.text()).not.toContain("of a")
})

it("does not read after a message when it was closed meanwhile", async () => {
  await writeDuringRead()
  wrapper.unmount()
  await reads[1].answer("two")
  expect(reads).toHaveLength(2)
})
