import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"

import ToolCallBlock from "@/features/chat/tools/ToolCallBlock.vue"
import ConversationMessage from "./ConversationMessage"

// Assistant messages that arrive without backend tool ids must still keep each
// tool/batch disclosure independent. The old ``expandedTools[tool.id]`` map
// collapsed every idless part onto the ``undefined`` key, so one click expanded
// them all.
describe("ConversationMessage idless tool expansion", () => {
  beforeEach(() => setActivePinia(createPinia()))

  it("keys idless tools inside one batch by structural position", async () => {
    const wrapper = mount(ConversationMessage, {
      props: {
        message: {
          id: "a",
          role: "assistant",
          parts: [
            { type: "tool", kind: "tool", name: "one", status: "done", result: "first-output" },
            { type: "tool", kind: "tool", name: "two", status: "done", result: "second-output" },
            { type: "tool", kind: "tool", name: "three", status: "done", result: "third-output" },
          ],
        },
      },
    })

    const batch = wrapper.get(".kt-conversation-part.is-tool-batch")
    expect(batch.text()).toContain("3 tool calls")
    await batch.get("[aria-expanded]").trigger("click")

    // Row 0 is the batch header; rows 1..3 are the tool headers.
    await wrapper.findAll(".kt-conversation-part.is-tool-batch [aria-expanded]")[1].trigger("click")

    const blocks = wrapper.findAllComponents(ToolCallBlock)
    expect(blocks.map((block) => block.props("expanded"))).toEqual([true, false, false])
    expect(blocks[0].text()).toContain("first-output")
  })

  it("keeps a call open that becomes one of a batch, until the head is pressed", async () => {
    const parts = ["one", "two", "three"].map((name) => ({
      type: "tool",
      kind: "tool",
      id: name,
      name,
      status: "done",
      result: `${name}-output`,
    }))
    const message = (count) => ({ id: "a", role: "assistant", parts: parts.slice(0, count) })
    const wrapper = mount(ConversationMessage, { props: { message: message(2) } })
    const shown = () =>
      wrapper.findAllComponents(ToolCallBlock).map((block) => block.props("expanded"))
    await wrapper.findAll("[aria-expanded]")[0].trigger("click")
    expect(shown()).toEqual([true, false])

    await wrapper.setProps({ message: message(3) })
    expect(shown()).toEqual([true, false, false])
    // Its last open call closes alone; the batch stays as it is.
    await wrapper.findAll("[aria-expanded]")[1].trigger("click")
    expect(shown()).toEqual([false, false, false])
    await wrapper.findAll("[aria-expanded]")[0].trigger("click")
    expect(shown()).toEqual([])
  })

  it("keeps a thought open that moves into a batch, from before its calls and from after them", async () => {
    const call = (id) => ({ type: "tool", kind: "tool", id, name: id, status: "done", result: "" })
    const thought = (id) => ({ type: "reasoning", id, text: `${id} in full` })
    const parts = [thought("t0"), call("a"), thought("t1"), call("b"), thought("t2"), call("c")]
    const message = (count) => ({
      id: "a",
      role: "assistant",
      parts: parts.slice(0, count),
      _streaming: true,
    })
    const wrapper = mount(ConversationMessage, { props: { message: message(2) } })
    const inBatch = () => wrapper.findAll(".is-tool-batch details").map((one) => one.element.open)
    const press = async (one) => {
      one.element.open = !one.element.open
      await one.trigger("toggle")
    }
    expect(inBatch()).toEqual([])
    await press(wrapper.get(".is-reasoning details"))

    await wrapper.setProps({ message: message(5) })
    expect(inBatch()).toEqual([true, false])
    await press(wrapper.get(".is-reasoning details"))
    await press(wrapper.get(".is-tool-batch details"))

    await wrapper.setProps({ message: message(6) })
    expect(wrapper.find(".is-reasoning").exists()).toBe(false)
    expect(inBatch()).toEqual([false, false, true])
    expect(wrapper.text()).toContain("t2 in full")
  })

  it("does not let two idless batches share an expansion key", async () => {
    const tool = (name, result) => ({ type: "tool", kind: "tool", name, status: "done", result })
    const wrapper = mount(ConversationMessage, {
      props: {
        message: {
          id: "a",
          role: "assistant",
          parts: [
            tool("one", "first-output"),
            tool("two", "second-output"),
            tool("three", "third-output"),
            { type: "text", content: "gap" },
            tool("four", "fourth-output"),
            tool("five", "fifth-output"),
            tool("six", "sixth-output"),
          ],
        },
      },
    })

    const batches = wrapper.findAll(".kt-conversation-part.is-tool-batch")
    expect(batches).toHaveLength(2)

    await batches[0].get("[aria-expanded]").trigger("click")

    const refreshed = wrapper.findAll(".kt-conversation-part.is-tool-batch")
    // Only the clicked batch expands its three tool rows; the other stays shut.
    expect(refreshed[0].findAll("[aria-expanded]")).toHaveLength(4)
    expect(refreshed[1].findAll("[aria-expanded]")).toHaveLength(1)
    expect(
      wrapper.findAllComponents(ToolCallBlock).map((block) => block.props("expanded")),
    ).toEqual([false, false, false])
  })
})
