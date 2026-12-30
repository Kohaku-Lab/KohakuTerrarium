import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { h } from "vue"
import { beforeEach, describe, expect, it } from "vitest"

import { providePearlHost } from "@/features/canvas/cards/pearlHost"

import ToolCallBatch from "./ToolCallBatch.vue"
import ToolCallBlock from "./ToolCallBlock.vue"

beforeEach(() => setActivePinia(createPinia()))

describe("ToolCallBatch — generated media", () => {
  it("previews image and video results while the batch stays collapsed", () => {
    const imageUrl = "/api/sessions/s1/artifacts/generated_images/grok.jpeg"
    const videoUrl = "/api/sessions/s1/artifacts/generated_videos/grok.mp4"
    const wrapper = mount(ToolCallBatch, {
      props: {
        expanded: false,
        tools: [
          {
            id: "image",
            name: "grok_image_gen",
            args: { prompt: "a cart", title: "Cart icon" },
            kind: "tool",
            status: "done",
            resultParts: [{ type: "image_url", image_url: { url: imageUrl } }],
          },
          {
            id: "video",
            name: "video_gen",
            kind: "tool",
            status: "done",
            resultParts: [
              {
                type: "file",
                file: { path: videoUrl, name: "grok.mp4", mime: "video/mp4" },
              },
            ],
          },
          { id: "read", name: "read", kind: "tool", status: "done" },
        ],
      },
    })

    expect(wrapper.find(`img[src="${imageUrl}"]`).exists()).toBe(true)
    expect(wrapper.find("figcaption").text()).toBe("Cart icon")
    expect(wrapper.find(`video[src="${videoUrl}"]`).exists()).toBe(true)
  })

  it.each([
    ["in a chat with pearl cards", true, "v1", false],
    ["when no pearl was kept", true, undefined, true],
    ["where no cards are drawn", false, "v1", true],
  ])("shows the picture of a canvas call %s: only once", (_, hasCards, version_id, isShown) => {
    const tc = {
      id: "poster",
      name: "canvas",
      kind: "tool",
      status: "done",
      resultParts: [{ type: "image_url", image_url: { url: "/api/sessions/s1/artifacts/p.png" } }],
      resultMeta: { canvas_preview: { kind: "image", pearl_id: "i1", version_id } },
    }
    const pictures = (component, props) => {
      const Host = {
        setup() {
          if (hasCards) providePearlHost({})
          return () => h(component, props)
        },
      }
      return mount(Host).findAll("img").length > 0
    }
    expect(pictures(ToolCallBlock, { tc })).toBe(isShown)
    expect(pictures(ToolCallBatch, { tools: [tc] })).toBe(isShown)
    expect(pictures(ToolCallBlock, { tc, expanded: true })).toBe(true)
  })

  it("keeps unpinned media (a file the creature looked at) out of the collapsed strip", () => {
    const imageUrl = "/api/sessions/s1/artifacts/generated_images/grok.jpeg"
    const wrapper = mount(ToolCallBatch, {
      props: {
        expanded: false,
        tools: [
          {
            id: "image",
            name: "grok_image_gen",
            kind: "tool",
            status: "done",
            resultParts: [{ type: "image_url", image_url: { url: imageUrl } }],
          },
          {
            id: "read",
            name: "read",
            kind: "tool",
            status: "done",
            resultParts: [{ type: "image_url", image_url: { url: "file:///tmp/seen.png" } }],
            resultMeta: { media: { persist: false, pinned: false } },
          },
        ],
      },
    })

    expect(wrapper.find(`img[src="${imageUrl}"]`).exists()).toBe(true)
    expect(wrapper.findAll("img").length).toBe(1)
  })
})

describe("the closed line of a run", () => {
  const call = (id, name, more = {}) => ({ id, name, kind: "tool", status: "done", ...more })
  const thought = { type: "reasoning", id: "t", text: "Is it wet?" }
  const running = { status: "running" }
  const held = { result: '{"held_for": "desk"}' }
  const failed = { status: "error", result: "ERROR: Command exited with code 7\n" }
  it.each([
    ["the thought that is written", [call("a", "read"), thought], true, ["Thinking", "Is it wet?"]],
    [
      "the call that runs",
      [thought, call("a", "read"), call("b", "bash", running)],
      true,
      ["bash"],
    ],
    ["the last call", [call("a", "read"), call("b", "glob")], true, ["glob"]],
    ["whose message waits", [call("a", "read"), call("b", "send_channel", held)], false, ["desk"]],
    ["the only call", [thought, call("a", "read")], false, ["read"]],
    ["why the only call failed", [thought, call("a", "bash", failed)], false, ["bash", "7", "✗"]],
    ["why one of them failed", [call("a", "bash", failed), call("b", "read")], false, ["7", "1 ✗"]],
  ])("says %s", (_, parts, live, expected) => {
    const tools = parts.filter((part) => part !== thought)
    const line = mount(ToolCallBatch, { props: { parts, tools, live } }).text()
    for (const words of expected) expect(line).toContain(words)
  })
})
