import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { h, nextTick } from "vue"
import { beforeEach, expect, it } from "vitest"

import ChatTranscriptSection from "@/features/chat/message/row/ChatTranscriptSection"
import ConversationMessage from "@/features/chat/message/row/ConversationMessage"

import ToolCallBatch from "./ToolCallBatch.vue"
import ToolCallBlock from "./ToolCallBlock.vue"

beforeEach(() => setActivePinia(createPinia()))

const call = (id, more = {}) => ({
  type: "tool",
  kind: "tool",
  id,
  jobId: id,
  name: "write",
  status: "done",
  result: `out ${id}`,
  ...more,
})
const words = (content) => ({ type: "text", content })
const thought = { type: "reasoning", text: "hm" }
const helper = call("s", { kind: "subagent", name: "agent_explore" })
const row = (id, parts, turnIndex = 1) => ({ id, role: "assistant", turnIndex, parts })
const asked = (jobId, more = { replied: true, repliedActionId: "allow_once" }) => ({
  id: `ui-${jobId}`,
  eventId: `ui-${jobId}`,
  role: "ui_event",
  uiEventType: "confirm",
  interactive: true,
  payload: { tool: "write", job_id: jobId, options: [{ id: "allow_once", label: "Allow once" }] },
  ...more,
})

function transcript(messages) {
  const contexts = {}
  const wrapper = mount(ChatTranscriptSection, {
    props: {
      messages,
      renderMessage: (message, context) => {
        contexts[message.id] = context
        return h("div", { "data-row": message.id }, [h(ConversationMessage, { message })])
      },
    },
  })
  return { wrapper, contexts }
}

/** What stands in each row: a batch as the ids of its calls, else what the part is. */
const drawn = (wrapper) =>
  wrapper.findAll("[data-row]").map((one) => [
    one.attributes("data-row"),
    ...one.findAll(".kt-conversation-part").map((part) => {
      const calls = part.find("[data-calls]")
      return calls.exists() ? calls.attributes("data-calls").split("\n").join("+") : part.text()
    }),
  ])

const [a, b, c] = ["a", "b", "c"].map((id) => call(id))
it.each([
  [
    "over every answered approval, up to the words",
    [
      row("1", [words("I write."), a]),
      asked("a"),
      row("2", [b]),
      asked("b"),
      row("3", [c, words("Done.")]),
    ],
    [
      ["1", "I write.", "a+b+c"],
      ["3", "Done."],
    ],
  ],
  [
    "over blank text",
    [row("1", [a, b, words("\n")]), asked("b"), row("2", [words(" "), c])],
    [["1", "a+b+c"]],
  ],
  [
    "two stay two rows, of one message",
    [row("1", [a]), asked("a"), row("2", [b])],
    [["1", "a", "b"]],
  ],
  [
    "not over an open question",
    [row("1", [a, b]), asked("b", {}), row("2", [c])],
    [["1", "a", "b"], ["ui-b"], ["2", "c"]],
  ],
  [
    "over the thoughts between them, also those at the end of a row",
    [
      row("1", [a, thought]),
      asked("a"),
      row("2", [thought, b, thought]),
      asked("b"),
      row("3", [c, thought, words("Done.")]),
    ],
    [
      ["1", "a+b+c"],
      ["3", "Thinkinghm", "Done."],
    ],
  ],
  [
    "with the thought at the end of all, or before a helper",
    [
      row("1", [thought, a]),
      asked("a"),
      row("2", [b, thought, helper]),
      asked("b"),
      row("3", [c]),
      asked("c"),
      row("4", [thought, call("d"), thought]),
    ],
    [
      ["1", "a+b"],
      ["2", "s"],
      ["3", "c+d"],
    ],
  ],
  [
    "without it while the answer is being written",
    [row("1", [a, b]), asked("b"), { ...row("2", [c, thought]), _streaming: true }],
    [
      ["1", "a+b+c"],
      ["2", "Thinkinghm"],
    ],
  ],
  [
    "a thought before words stays in its row",
    [row("1", [a, b]), asked("b"), row("2", [c, thought]), asked("c"), row("3", [words("Done.")])],
    [
      ["1", "a+b+c"],
      ["2", "Thinkinghm"],
      ["3", "Done."],
    ],
  ],
  [
    "not over words or a helper",
    [
      row("1", [a, words("Now b.")]),
      asked("a"),
      row("2", [b, helper]),
      asked("b"),
      row("3", [c]),
      asked("c"),
      row("4", [thought, call("d")]),
    ],
    [
      ["1", "a", "Now b."],
      ["2", "b", "s"],
      ["3", "c+d"],
    ],
  ],
  [
    "not into another turn",
    [row("1", [a, b]), asked("b"), row("2", [c], 2)],
    [
      ["1", "a", "b"],
      ["2", "c"],
    ],
  ],
])("calls stand together: %s", (_, messages, expected) => {
  const { wrapper } = transcript(messages)
  expect(drawn(wrapper)).toEqual(expected)
  // Whoever looks for a message finds its place, also when another one draws it.
  const marks = wrapper.findAll("[data-message-id]").map((one) => one.attributes("data-message-id"))
  expect(marks).toEqual(messages.map(({ id }) => id))
})

it("what is open stays open when the question between is answered, and the row ends the answer", async () => {
  const first = row("1", [a, b])
  const last = row("2", [c, call("d")])
  const { wrapper, contexts } = transcript([first, asked("b", {}), last])
  const open = () =>
    wrapper
      .findAllComponents(ToolCallBlock)
      .filter((one) => one.props("expanded"))
      .map((one) => one.props("tc").id)
  await wrapper.get("[data-row='2'] [aria-expanded]").trigger("click")
  expect(open()).toEqual(["c"])
  expect(contexts[1].endsAnswer).toBe(false)

  await wrapper.setProps({ messages: [first, asked("b"), last] })
  await nextTick()
  expect(drawn(wrapper)).toEqual([["1", "a+b+c+d"]])
  expect(open()).toEqual(["c"])
  expect([contexts[1].endsAnswer, contexts[1].lastMessage.id]).toEqual([true, "2"])

  // A call that begins now joins them, and one closed here stays closed.
  await wrapper.findAll("[data-row='1'] [aria-expanded]")[3].trigger("click")
  const more = row("2", [...last.parts, call("e")])
  await wrapper.setProps({ messages: [first, asked("b"), more] })
  await nextTick()
  expect(drawn(wrapper)).toEqual([["1", "a+b+c+d+e"]])
  expect(open()).toEqual([])
  expect(wrapper.getComponent(ToolCallBatch).props("expanded")).toBe(true)
})
