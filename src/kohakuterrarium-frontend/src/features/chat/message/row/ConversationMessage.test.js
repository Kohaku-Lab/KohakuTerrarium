import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { defineComponent, h } from "vue"
import { beforeEach, describe, expect, it, vi } from "vitest"

const { computeRenderGroupsSpy } = vi.hoisted(() => ({ computeRenderGroupsSpy: vi.fn() }))
vi.mock("@/features/chat/tools/chatToolGrouping.js", async (importOriginal) => {
  const actual = await importOriginal()
  computeRenderGroupsSpy.mockImplementation(actual.computeRenderGroups)
  return { ...actual, computeRenderGroups: computeRenderGroupsSpy }
})

import ConversationMessage from "./ConversationMessage"
import { registerWidgetRenderer, unregisterWidgetRenderer } from "@/ext/kinds/chat/widgets"

const TextRenderer = defineComponent({
  props: { content: { type: String, default: "" } },
  setup(props) {
    return () => h("span", { class: "test-markdown" }, props.content)
  },
})

const ToolRenderer = defineComponent({
  props: { tool: { type: Object, required: true } },
  emits: ["toggle"],
  setup(props, { emit }) {
    return () => h("button", { class: "test-tool", onClick: () => emit("toggle") }, props.tool.name)
  },
})

describe("ConversationMessage", () => {
  beforeEach(() => {
    // The shared media leaves resolve labels through the locale store, so an
    // active pinia is required when image parts mount.
    setActivePinia(createPinia())
    computeRenderGroupsSpy.mockClear()
  })

  it("preserves user content part order and delegates host-specific files", () => {
    const wrapper = mount(ConversationMessage, {
      props: {
        message: {
          id: "u",
          role: "user",
          contentParts: [
            { type: "text", text: "before" },
            { type: "file", file: { name: "notes.txt" } },
            { type: "text", text: "after" },
          ],
        },
        renderText: (content) => h(TextRenderer, { content }),
        renderContentPart: (part) =>
          part.type === "file" ? h("span", { class: "test-file" }, part.file.name) : null,
      },
    })

    expect(wrapper.findAll(".kt-conversation-part").map((node) => node.text())).toEqual([
      "before",
      "notes.txt",
      "after",
    ])
  })

  it("preserves assistant part order and delegates tool rendering", () => {
    const wrapper = mount(ConversationMessage, {
      props: {
        message: {
          id: "a",
          role: "assistant",
          parts: [
            { type: "text", content: "before" },
            { id: "t", type: "tool", name: "read", status: "done" },
            { type: "text", content: "after" },
          ],
        },
        renderText: (content) => h(TextRenderer, { content }),
        renderTool: (tool) => h(ToolRenderer, { tool }),
      },
    })

    expect(wrapper.findAll(".kt-conversation-part").map((node) => node.text())).toEqual([
      "before",
      "read",
      "after",
    ])
  })

  it("renders compact metadata and keeps its injected summary collapsed by default", () => {
    const renderText = vi.fn((content) => h(TextRenderer, { content }))
    const wrapper = mount(ConversationMessage, {
      props: {
        message: {
          id: "compact-1",
          role: "compact",
          round: 3,
          messagesCompacted: 12,
          summary: "**condensed** context",
        },
        renderText,
      },
    })

    const disclosure = wrapper.get("button.kt-conversation-compact__header")
    expect(disclosure.text()).toContain("Context Compacted (round 3)")
    expect(disclosure.text()).toContain("12 messages summarized")
    expect(disclosure.attributes("aria-expanded")).toBe("false")
    expect(disclosure.attributes("aria-controls")).toBeTruthy()
    expect(wrapper.find(".kt-conversation-compact__summary").exists()).toBe(false)
    expect(wrapper.text()).not.toContain("condensed context")
    expect(renderText).not.toHaveBeenCalled()
  })

  it("expands compact summaries with pointer and native keyboard activation", async () => {
    const wrapper = mount(ConversationMessage, {
      props: {
        message: {
          id: "compact-2",
          role: "compact",
          summary: "summary markdown",
          withMemory: true,
        },
        renderText: (content) => h(TextRenderer, { content }),
      },
    })
    const disclosure = wrapper.get("button.kt-conversation-compact__header")

    await disclosure.trigger("click")
    expect(disclosure.attributes("aria-expanded")).toBe("true")
    expect(wrapper.get(".kt-conversation-compact__summary").attributes("id")).toBe(
      disclosure.attributes("aria-controls"),
    )
    expect(wrapper.get(".test-markdown").text()).toBe("summary markdown")
    expect(disclosure.text()).toContain("memory kept word for word")

    await disclosure.trigger("keydown", { key: " " })
    await disclosure.trigger("click")
    expect(disclosure.attributes("aria-expanded")).toBe("false")
    expect(wrapper.find(".test-markdown").exists()).toBe(false)
  })

  it("does not recompute assistant tool groups for an unrelated prop rerender", async () => {
    computeRenderGroupsSpy.mockClear()
    const parts = [
      { type: "tool", id: "read-1", name: "read", status: "done" },
      { type: "tool", id: "read-2", name: "read", status: "done" },
      { type: "tool", id: "bash-1", name: "bash", status: "running" },
    ]
    const message = { id: "assistant", role: "assistant", parts }
    const wrapper = mount(ConversationMessage, { props: { message, bare: false } })

    const callsAfterMount = computeRenderGroupsSpy.mock.calls.length
    expect(callsAfterMount).toBeGreaterThanOrEqual(1)
    expect(computeRenderGroupsSpy).toHaveBeenLastCalledWith(parts, expect.anything())

    await wrapper.setProps({ bare: true })

    expect(computeRenderGroupsSpy).toHaveBeenCalledTimes(callsAfterMount)

    const nextParts = [...parts, { type: "text", id: "follow-up", content: "updated" }]
    await wrapper.setProps({ message: { ...message, parts: nextParts } })

    expect(computeRenderGroupsSpy).toHaveBeenCalledTimes(callsAfterMount + 1)
    expect(computeRenderGroupsSpy).toHaveBeenLastCalledWith(nextParts, expect.anything())
  })

  it("rejects unsafe image URLs and preserves clear-message counts", () => {
    const image = mount(ConversationMessage, {
      props: {
        message: {
          role: "assistant",
          parts: [{ type: "image_url", image_url: { url: "javascript:alert(1)" } }],
        },
      },
    })
    expect(image.find("img").exists()).toBe(false)

    const clear = mount(ConversationMessage, {
      props: { message: { role: "clear", messagesCleared: 12 } },
    })
    expect(clear.text()).toContain("12 messages")
  })

  it("keeps reasoning lazy and expanded while streamed text changes", async () => {
    const longReasoning = "think ".repeat(100)
    const message = {
      role: "assistant",
      parts: [
        { id: "reason", type: "reasoning", source: "reasoning_content", text: longReasoning },
      ],
    }
    const wrapper = mount(ConversationMessage, { props: { message } })

    expect(wrapper.get(".reasoning-preview").text()).toBe(`${longReasoning.slice(0, 240)}…`)
    expect(wrapper.find(".reasoning-full").exists()).toBe(false)
    expect(wrapper.text()).not.toContain(longReasoning)

    const details = wrapper.get("details")
    details.element.open = true
    await details.trigger("toggle")
    expect(wrapper.get(".reasoning-full").element.textContent).toBe(longReasoning)

    const streamedMessage = {
      ...message,
      parts: [{ ...message.parts[0], text: `${message.parts[0].text}streamed` }],
    }
    await wrapper.setProps({ message: streamedMessage })
    expect(wrapper.get("details").element.open).toBe(true)
    expect(wrapper.get(".reasoning-full").text()).toContain("streamed")
  })

  it("renders a widget message and emits its messages and state", async () => {
    const Probe = defineComponent({
      props: { widget: Object, host: Object },
      setup(props) {
        return () =>
          h(
            "button",
            {
              class: "probe",
              onClick: () => {
                props.host.send("pick", { v: props.widget.spec.v })
                props.host.setState({ seen: true })
              },
            },
            props.widget.title,
          )
      },
    })
    registerWidgetRenderer("probe.widget", Probe)
    const wrapper = mount(ConversationMessage, {
      props: {
        message: {
          role: "widget",
          eventId: "w_9",
          renderer: "probe.widget",
          title: "Probe",
          spec: { v: 7 },
          interactive: true,
        },
      },
    })
    await wrapper.get(".probe").trigger("click")
    expect(wrapper.emitted("widget-message")).toEqual([
      [{ eventId: "w_9", name: "pick", data: { v: 7 } }],
    ])
    expect(wrapper.emitted("widget-state")).toEqual([[{ eventId: "w_9", state: { seen: true } }]])
    unregisterWidgetRenderer("probe.widget")
  })
})
