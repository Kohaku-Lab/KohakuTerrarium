import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { h } from "vue"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("mermaid", () => ({
  default: { initialize: vi.fn(), render: vi.fn(async () => ({ svg: "<svg></svg>" })) },
}))

vi.mock("@/features/chat/composer/chatAttachments", () => ({
  buildMessageParts: async (text) => text,
  contentToEditableDraft: (content) => ({
    text: typeof content === "string" ? content : "",
    attachments: [],
  }),
  formatBytes: (size) => String(size),
  MAX_ATTACHMENT_BYTES: 10_000,
  MAX_IMAGE_BYTES: 10_000,
}))

import AssistantText from "./AssistantText.vue"
import { STREAM_PACE_MS } from "./pacedContent.js"
import ChatMessage from "@/features/chat/message/ChatMessage.vue"
import InlineUiBlock from "@/features/chat/widgets/ktui/InlineUiBlock.vue"
import { blockHash } from "@/features/chat/widgets/ktui/blockId.js"
import { provideCodePin } from "@/features/chat/markdown/codePin.js"
import MarkdownRenderer from "@/features/chat/markdown/MarkdownRenderer.vue"
import { useCanvasStore } from "@/features/canvas/store/canvas"
import { useChatStore } from "@/features/chat/store/chat"

const BLOCK = '<ui><state n={2}/><button send="Pick {n}">Pick</button></ui>'

beforeEach(() => {
  Object.defineProperty(window, "localStorage", {
    configurable: true,
    value: { getItem: vi.fn(() => null), setItem: vi.fn(), removeItem: vi.fn() },
  })
  setActivePinia(createPinia())
})

async function paceElapsed() {
  await new Promise((resolve) => setTimeout(resolve, STREAM_PACE_MS + 20))
  await flushPromises()
}

describe("AssistantText", () => {
  it("keeps the single renderer path for text without a block", () => {
    const w = mount(AssistantText, { props: { content: "Plain **text** with <ul> tags" } })
    expect(w.findAllComponents(MarkdownRenderer)).toHaveLength(1)
    expect(w.find('[data-test="assistant-text"]').exists()).toBe(false)
  })

  it("draws markdown around a block and never shows the tags as text", () => {
    const w = mount(AssistantText, { props: { content: `Before\n\n${BLOCK}\n\nAfter` } })
    expect(w.findAllComponents(MarkdownRenderer).map((m) => m.props("content"))).toEqual([
      "Before\n\n",
      "\n\nAfter",
    ])
    expect(w.findAllComponents(InlineUiBlock)).toHaveLength(1)
    expect(w.text()).not.toContain("<ui")
    expect(w.text()).not.toContain("<button")
  })

  it("streaming appends reuse earlier segments and hold back a partial <ui tag", async () => {
    const w = mount(AssistantText, { props: { content: "Intro\n<u", streaming: true } })
    expect(w.text()).not.toContain("<u")
    const first = w.findAllComponents(MarkdownRenderer)[0]
    await w.setProps({ content: `Intro\n${BLOCK.slice(0, 20)}` })
    await paceElapsed()
    await w.setProps({ content: `Intro\n${BLOCK}\nmore` })
    // A chunk inside the pace window is not parsed until the window ends.
    expect(w.findAllComponents(MarkdownRenderer)).toHaveLength(1)
    await paceElapsed()
    const renderers = w.findAllComponents(MarkdownRenderer)
    expect(renderers[0].vm.$.uid).toBe(first.vm.$.uid)
    expect(renderers[0].props("content")).toBe("Intro\n")
    expect(renderers[1].props("content")).toBe("\nmore")
    expect(w.text()).not.toContain("<ui")
  })

  it("leaves a settled block alone while the text after it keeps streaming", async () => {
    const chat = useChatStore()
    const updates = { InlineUiBlock: 0, UiTree: 0 }
    const w = mount(AssistantText, {
      props: {
        content: `Pick:\n${BLOCK}\nmore`,
        streaming: true,
        uiStore: chat,
        uiAddress: { tab: "main", turn: 1, branch: 1 },
      },
      global: {
        mixins: [
          {
            beforeUpdate() {
              const name = this.$.type.__name || this.$.type.name
              if (name in updates) updates[name]++
            },
          },
        ],
      },
    })
    const first = w.getComponent(InlineUiBlock).props("binding")
    expect(first.key).toBe(`main|1:1:${blockHash(BLOCK)}.0`)
    for (let i = 0; i < 3; i++) {
      await w.setProps({ content: `Pick:\n${BLOCK}\nmore${" text".repeat(i + 1)}` })
      await paceElapsed()
    }
    expect(w.text()).toContain("more text text text")
    expect(w.getComponent(InlineUiBlock).props("binding")).toBe(first)
    expect(updates).toEqual({ InlineUiBlock: 0, UiTree: 0 })
  })

  it("gives a block a new binding when its reply gains a turn address", async () => {
    const chat = useChatStore()
    const w = mount(AssistantText, {
      props: { content: BLOCK, uiStore: chat, uiAddress: { tab: "main" } },
    })
    const held = w.getComponent(InlineUiBlock).props("binding")
    await w.setProps({ uiAddress: { tab: "main", turn: 2, branch: 1 } })
    const keyed = w.getComponent(InlineUiBlock).props("binding")
    expect(keyed).not.toBe(held)
    expect(keyed.key).toBe(`main|2:1:${blockHash(BLOCK)}.0`)
  })

  it("passes the streaming flag and forwards say", async () => {
    const w = mount(AssistantText, { props: { content: BLOCK, streaming: true } })
    expect(w.getComponent(InlineUiBlock).props("streaming")).toBe(true)
    await w.get('[data-test="ktui-button"]').trigger("click")
    expect(w.emitted("say")).toEqual([["Pick 2"]])
  })
})

describe("MessageRow inline UI", () => {
  /** A reply in a page that has a canvas or, with `pin` null, has none. */
  function mountAssistant(content, part = {}, pin = () => {}) {
    const chat = useChatStore()
    const message = {
      role: "assistant",
      content,
      parts: [{ type: "text", content, ...part }],
      turnIndex: 1,
      branchId: 1,
      latestBranch: 1,
    }
    chat.messagesByTab.main = [message]
    chat.activeTab = "main"
    const send = vi.spyOn(chat, "send").mockResolvedValue(undefined)
    const props = { message, messageIdx: 0, tabId: "main" }
    const page = { setup: () => (provideCodePin(pin), () => h(ChatMessage, props)) }
    const w = mount(page, { global: { stubs: { ToolCallBlock: true, UIEventBlock: true } } })
    return { w, send, chat }
  }

  it("draws a block in an assistant reply and a click sends a normal user message", async () => {
    const { w, send } = mountAssistant(`Choose:\n${BLOCK}`)
    await w.get('[data-test="ktui-button"]').trigger("click")
    await flushPromises()
    expect(send).toHaveBeenCalledWith("Pick 2")
  })

  it("refuses a message that would run a slash command", async () => {
    const { w, send } = mountAssistant('<ui><button send="/clear">Reset</button></ui>')
    await w.get('[data-test="ktui-button"]').trigger("click")
    await flushPromises()
    expect(send).not.toHaveBeenCalled()
  })

  it("a streaming text part is passed as streaming", () => {
    const { w } = mountAssistant("<ui><text>par", { _streaming: true })
    expect(w.getComponent(InlineUiBlock).props("streaming")).toBe(true)
    expect(w.find('[data-test="inline-ui-error"]').exists()).toBe(false)
  })

  it("Open in canvas pins a page block on the canvas", async () => {
    const { w } = mountAssistant('<ui layout="page" title="Board"><text>hi</text></ui>')
    await w.get('[data-test="inline-ui-open-canvas"]').trigger("click")
    const canvas = useCanvasStore()
    expect(canvas.activeArtifact).toMatchObject({
      type: "ktui",
      lang: "ktui",
      content: '<ui layout="page" title="Board"><text>hi</text></ui>',
    })
  })

  it("offers no canvas in a page that has none", () => {
    const { w } = mountAssistant('<ui layout="page"><text>hi</text></ui>', {}, null)
    expect(w.text()).toContain("hi")
    expect(w.find('[data-test="inline-ui-open-canvas"]').exists()).toBe(false)
  })

  it("user text with <ui> stays plain markdown", () => {
    const chat = useChatStore()
    const message = {
      role: "user",
      content: BLOCK,
      turnIndex: 1,
      branchId: 1,
      latestBranch: 1,
      userPosition: 0,
    }
    chat.messagesByTab.main = [message]
    chat.activeTab = "main"
    const w = mount(ChatMessage, {
      props: { message, messageIdx: 0, tabId: "main" },
      global: { stubs: { ToolCallBlock: true, UIEventBlock: true } },
    })
    expect(w.findComponent(InlineUiBlock).exists()).toBe(false)
  })

  it("keeps block state per reply in the store, and holds it before the reply has a turn", async () => {
    const counter =
      '<ui><state n={1}/><button set={{n: n + 1}}>Add</button><stat label="N">{n}</stat></ui>'
    const { w, chat } = mountAssistant(counter)
    const block = `${blockHash(counter)}.0`
    await w.get('[data-test="ktui-button"]').trigger("click")
    expect(chat.inlineUiStateOf("main", 1, 1, block)).toEqual({ n: 2 })

    const holdSpy = vi.spyOn(chat, "holdInlineUiState")
    const live = {
      role: "assistant",
      content: counter,
      parts: [{ type: "text", content: counter }],
    }
    chat.messagesByTab.live = [live]
    const lw = mount(ChatMessage, {
      props: { message: live, messageIdx: 0, tabId: "live" },
      global: { stubs: { ToolCallBlock: true, UIEventBlock: true } },
    })
    await lw.get('[data-test="ktui-button"]').trigger("click")
    expect(holdSpy).toHaveBeenCalledWith("live", block, { n: 2 })
    expect(chat.inlineUiStateByTab.live).toBeUndefined()
  })

  it("shows recorded state for its block", async () => {
    const counter = '<ui><state n={1}/><stat label="N">{n}</stat></ui>'
    const chat = useChatStore()
    chat._handleInlineUiState("main", {
      ui_turn: 1,
      ui_branch: 1,
      block: `${blockHash(counter)}.0`,
      state: { n: 9 },
    })
    const { w } = mountAssistant(counter)
    await flushPromises()
    expect(w.get('[data-test="ktui-stat-value"]').text()).toBe("9")
  })
})
