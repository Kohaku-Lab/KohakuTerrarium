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

  const call = (id) => ({
    ...{ type: "tool", kind: "tool", id, name: id, status: "done" },
    result: `${id}-output`,
  })
  const thought = (id) => ({ type: "reasoning", id, text: `${id} in full` })
  const written = (parts) => ({ id: "a", role: "assistant", parts, _streaming: true })

  it("opens nothing by itself, from the first part to the last", async () => {
    const parts = [thought("t0"), call("a"), thought("t1"), call("b"), thought("t2")]
    const wrapper = mount(ConversationMessage, { props: { message: written(parts.slice(0, 1)) } })
    for (let count = 1; count <= parts.length; count++) {
      await wrapper.setProps({ message: written(parts.slice(0, count)) })
      expect(wrapper.findAll(".kt-conversation-part")).toHaveLength(1)
      expect(wrapper.find("[aria-expanded=true], details[open]").exists()).toBe(false)
    }
    await wrapper.setProps({
      message: {
        id: "a",
        role: "assistant",
        parts: [...parts, { type: "text", content: "Done." }],
      },
    })
    expect(wrapper.findAll(".kt-conversation-part")).toHaveLength(2)
    expect(wrapper.find("[aria-expanded=true], details[open]").exists()).toBe(false)
  })

  it("opens the only call of a run with the head, and keeps it open when others come", async () => {
    const parts = [thought("t0"), call("a"), call("b")]
    const wrapper = mount(ConversationMessage, { props: { message: written(parts.slice(0, 2)) } })
    const heads = () => wrapper.findAll("[data-testid=tool-toggle]")
    expect(heads()).toHaveLength(1)
    await heads()[0].trigger("click")
    // No second line for the call that the head is about.
    expect(heads()).toHaveLength(1)
    expect(wrapper.text()).toContain("a-output")

    await wrapper.setProps({ message: written(parts) })
    expect(heads().map((one) => one.attributes("aria-expanded"))).toEqual(["true", "true", "false"])
    expect(wrapper.text()).toContain("a-output")
    // The last open call closes alone; the run stays as it is until its head is pressed.
    await heads()[1].trigger("click")
    expect(heads()).toHaveLength(3)
    await heads()[0].trigger("click")
    expect(heads()).toHaveLength(1)
  })

  it("keeps a thought open that others join, and then opens the call that the head is about", async () => {
    const parts = [thought("t0"), call("a"), thought("t1")]
    const wrapper = mount(ConversationMessage, { props: { message: written(parts.slice(0, 1)) } })
    const thoughts = () => wrapper.findAll("details").map((one) => one.element.open)
    const first = wrapper.get("details")
    first.element.open = true
    await first.trigger("toggle")

    await wrapper.setProps({ message: written(parts) })
    expect(thoughts()).toEqual([true, false])
    expect(wrapper.text()).not.toContain("a-output")
    const head = wrapper.get("[data-testid=tool-toggle]")
    await head.trigger("click")
    expect(wrapper.text()).toContain("a-output")
    await head.trigger("click")
    expect(thoughts()).toEqual([])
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
