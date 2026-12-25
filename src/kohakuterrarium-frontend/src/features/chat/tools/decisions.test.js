import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { h, nextTick } from "vue"
import { beforeEach, expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", async (load) => ({
  ...(await load()),
  configAPI: { getModels: vi.fn(async () => []) },
}))

import ChatTranscriptSection from "@/features/chat/message/row/ChatTranscriptSection"
import UIEventBlock from "@/features/chat/message/UIEventBlock.vue"

import ToolCallBlock from "./ToolCallBlock.vue"

beforeEach(() => setActivePinia(createPinia()))

const OPTIONS = ["allow_once", "allow_session", "deny"].map((id) => ({ id, label: id }))
const call = (jobId) => ({
  id: `m-${jobId}`,
  role: "assistant",
  parts: [
    { type: "tool", id: jobId, jobId, name: "bash", args: { command: "ls" }, status: "done" },
  ],
})
const approval = (jobId, more = {}) => ({
  id: `ui-${jobId}`,
  eventId: `ui-${jobId}`,
  role: "ui_event",
  uiEventType: "confirm",
  interactive: true,
  payload: {
    tool: "bash",
    job_id: jobId,
    args: [{ name: "command", value: "ls" }],
    options: OPTIONS,
  },
  ...more,
})
const answered = (repliedActionId, repliedBy = "") => ({
  replied: true,
  repliedActionId,
  repliedBy,
})

function transcript(messages) {
  return mount(ChatTranscriptSection, {
    props: {
      messages,
      renderMessage: (message) =>
        message.role === "ui_event"
          ? h(UIEventBlock, { message })
          : h(ToolCallBlock, { tc: message.parts[0], expanded: false }),
    },
  })
}
const asked = (wrapper) => wrapper.findAllComponents(UIEventBlock).length
const notes = (wrapper) => wrapper.findAll("[data-testid='tool-decision']").map((one) => one.text())

it("an answered approval is one row with its tool call, which names the answer", async () => {
  const wrapper = transcript([call("a"), approval("a")])
  expect([asked(wrapper), notes(wrapper)]).toEqual([1, []])
  await wrapper.setProps({ messages: [call("a"), approval("a", answered("allow_once"))] })
  await nextTick()
  expect([asked(wrapper), notes(wrapper)]).toEqual([0, ["Allow once"]])
  expect(wrapper.find("[data-message-id='ui-a']").exists()).toBe(true)
})

it("a call that was allowed and then failed says why, not that it was allowed", () => {
  const failed = call("a")
  Object.assign(failed.parts[0], { status: "error", result: "ERROR: No such file\nTry another." })
  const wrapper = transcript([failed, approval("a", answered("allow_once"))])
  expect(wrapper.text()).toContain("No such file")
  expect(notes(wrapper)).toEqual([])
})

it.each([
  [answered("deny"), "Deny"],
  [answered("allow_once", "Ruby"), "Allow once · Ruby"],
  [{ timedOut: true }, "timed out"],
])("a refusal, somebody else's answer and none at all are told too", (ending, said) => {
  const wrapper = transcript([call("a"), approval("a", ending)])
  expect(asked(wrapper)).toBe(0)
  expect(notes(wrapper)[0].toLowerCase()).toContain(said.toLowerCase())
})

it("an approval without a row for its call keeps its own", () => {
  const ofSubagent = approval("", answered("allow_once"))
  const wrapper = transcript([call("a"), ofSubagent, approval("gone", answered("deny"))])
  expect([asked(wrapper), notes(wrapper)]).toEqual([2, []])
})

it("an answered question of ask keeps its card beside the call that waited for it", () => {
  const question = approval("ask_1", answered("yes"))
  question.uiEventType = "ask_text"
  question.payload = { job_id: "ask_1", question_id: "q_1a2b3c", title: "Merge?", wait: true }
  const wrapper = transcript([call("ask_1"), question])
  expect(asked(wrapper)).toBe(1)
  expect(notes(wrapper)).toEqual([])
})
