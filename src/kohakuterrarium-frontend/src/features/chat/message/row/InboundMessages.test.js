// What other creatures sent, drawn by the transcript through the real message row.
import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { defineComponent, h, nextTick, ref } from "vue"
import { beforeEach, describe, expect, it } from "vitest"

import ChatTranscriptSection from "./ChatTranscriptSection.js"
import InboundMessages from "./InboundMessages.vue"
import MessageRow from "./MessageRow.vue"
import { CREATURE_NAMES_KEY, SENDER_SCOPE_KEY } from "./senderScope.js"

const direct = (id, from, preview) => ({
  id,
  role: "wire_inbound",
  from,
  preview,
  withContent: true,
})
const said = (id, sender, text, answered = {}) => ({
  id,
  role: "trigger",
  channel: "team",
  content: "x",
  sender,
  triggerContent: text,
  ...answered,
})
/** Its text, the parts of a row apart as they are on screen. */
function words(wrapper) {
  const walker = document.createTreeWalker(wrapper.element, NodeFilter.SHOW_TEXT)
  const parts = []
  while (walker.nextNode()) parts.push(walker.currentNode.textContent.trim())
  return parts.filter(Boolean).join(" ")
}

const Scope = defineComponent({
  props: { sender: { type: String, default: "" } },
  setup:
    (props, { slots }) =>
    () =>
      h("div", { "data-scope": props.sender }, slots.default?.()),
})

function transcript(messages) {
  return mount(ChatTranscriptSection, {
    props: {
      messages,
      renderMessage: (message, context) =>
        h(MessageRow, { message, messageIdx: context.absoluteIndex, tabId: "main" }),
    },
    global: { plugins: [createPinia()], provide: { [SENDER_SCOPE_KEY]: Scope } },
  })
}

describe("InboundMessages", () => {
  beforeEach(() => setActivePinia(createPinia()))

  it("shows messages taken together as one bar that opens in their order and stays open", async () => {
    const messages = [
      direct("a", "alice", "The notes are written."),
      said("b", "alice", "Carol is away."),
    ]
    const wrapper = transcript([messages[0]])
    await wrapper.find("[role=button]").trigger("click")
    await wrapper.setProps({ messages })
    let bar = wrapper.findComponent(InboundMessages)
    expect(words(bar)).toContain("alice · 2 messages")
    const rows = () => bar.findAll("[data-testid=inbound-list] > div").map(words)
    expect(rows()).toEqual(["direct The notes are written.", "#team Carol is away."])

    await wrapper.setProps({
      messages: [
        ...messages,
        said("c", "carol", "Only until noon."),
        {
          id: "t",
          role: "assistant",
          content: "Fine.",
          parts: [{ type: "text", content: "Fine." }],
        },
        direct("d", "alice", "later"),
      ],
    })
    await nextTick()
    const bars = wrapper.findAllComponents(InboundMessages)
    expect(bars).toHaveLength(2)
    bar = bars[0]
    expect(words(bar.find("[data-testid=inbound-heading]"))).toBe("3 messages alice ×2 carol ×1")
    expect(rows()).toEqual([
      "alice direct The notes are written.",
      "alice #team Carol is away.",
      "carol #team Only until noon.",
    ])
    expect(bar.findAll("[data-scope]").map((el) => el.attributes("data-scope"))).toEqual([
      "alice",
      "alice",
      "carol",
    ])
    // Every message can still be found by its id.
    expect(
      wrapper.findAll("[data-message-id]").map((el) => el.attributes("data-message-id")),
    ).toEqual(["a", "b", "c", "t", "d"])
  })

  it("calls the user You, and a creature by its name whatever that is", async () => {
    const one = transcript([said("a", "human", "Morning.")])
    expect(words(one)).toBe("You #team Morning.")
    const several = transcript([
      said("a", "human", "Morning."),
      said("b", "alice", "Hi."),
      direct("c", "human", "From a creature."),
    ])
    const bar = several.findComponent(InboundMessages)
    expect(words(bar.find("[data-testid=inbound-heading]"))).toBe(
      "3 messages You ×1 alice ×1 human ×1",
    )
    await bar.find("[role=button]").trigger("click")
    expect(bar.findAll("[data-testid=inbound-list] > div").map(words)[0]).toBe("You #team Morning.")
  })

  it("says of each message whom it answers, alone, in a closed and an open group", async () => {
    const answers = (sender, text) => ({ replyTo: "m1", quote: { sender, sender_id: "", text } })
    const messages = [
      said("a", "human", "Yes, do.", answers("bob", "Shall I start?")),
      said("b", "human", "And tell carol.", answers("human", "Morning.")),
    ]
    const wrapper = transcript([messages[0]])
    expect(words(wrapper)).toBe("bob Shall I start? You #team Yes, do.")
    await wrapper.setProps({ messages })
    expect(words(wrapper)).toBe("You · 2 messages You And tell carol.")
    await wrapper.find("[role=button]").trigger("click")
    expect(wrapper.findAll("[data-testid=inbound-list] > div").map(words)).toEqual([
      "#team bob Shall I start? Yes, do.",
      "#team You Morning. And tell carol.",
    ])
  })

  it("leaves a timer its own bar between two groups", () => {
    const tick = { id: "t", role: "trigger", content: "clock", triggerContent: "tick", channel: "" }
    const wrapper = transcript([
      direct("a", "alice", "1"),
      direct("b", "alice", "2"),
      tick,
      direct("c", "alice", "3"),
      direct("d", "alice", "4"),
    ])
    expect(wrapper.findAllComponents(InboundMessages)).toHaveLength(2)
    expect(words(wrapper)).toMatch(/2 messages.*Triggered by clock.*2 messages/)
  })
})

it("calls who sent it by name when a saved message only has an id", () => {
  const names = ref(new Map([["scout_9b4f82e2", "scout"]]))
  const messages = [direct("1", "scout_9b4f82e2", "Seven files."), direct("2", "lead", "Thanks.")]
  const wrapper = mount(InboundMessages, {
    props: {
      messages: messages.map(({ id, from, preview }) => ({ id, from, channel: "", text: preview })),
    },
    global: { provide: { [CREATURE_NAMES_KEY]: names } },
  })
  expect(words(wrapper)).toContain("scout ×1 lead ×1")
})
