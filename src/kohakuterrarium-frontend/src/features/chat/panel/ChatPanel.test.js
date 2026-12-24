import { readFileSync } from "node:fs"
import { fileURLToPath } from "node:url"

import { compileStyle, parse } from "@vue/compiler-sfc"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { defineComponent, h, onMounted, ref } from "vue"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import ChatPanel from "./ChatPanel.vue"
import { useChatStore } from "@/features/chat/store/chat"

const mountedWrappers = new Set()

function mountChatPanel(options) {
  const wrapper = mount(ChatPanel, options)
  mountedWrappers.add(wrapper)
  return wrapper
}

beforeEach(() => {
  const values = new Map()
  vi.stubGlobal("localStorage", {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, String(value)),
    removeItem: (key) => values.delete(key),
  })
  setActivePinia(createPinia())
})

afterEach(() => {
  for (const wrapper of mountedWrappers) {
    if (wrapper.exists()) wrapper.unmount()
  }
  mountedWrappers.clear()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe("ChatPanel render window", () => {
  function mountPanel(chat) {
    chat._instanceId = "graph_1"
    chat._instanceGraphId = "graph_1"
    if (!chat.activeTab) chat.activeTab = "kohaku"
    if (!chat.tabs.length) chat.tabs = ["kohaku"]
    return mount(ChatPanel, {
      props: {
        instance: {
          id: "graph_1",
          graph_id: "graph_1",
          creatures: [{ name: "kohaku", status: "idle" }],
        },
      },
      global: {
        provide: { chatStore: chat },
        stubs: {
          ChatMessage: {
            props: ["message", "prevMessage", "messageIdx", "tabId"],
            template: '<div class="chat-message-stub">{{ message?.id }}</div>',
          },
          SiteChip: true,
          StatusDot: true,
        },
      },
    })
  }

  function seedMessages(chat, count) {
    chat.messagesByTab = {
      kohaku: Array.from({ length: count }, (_, i) => ({
        id: `m_${i}`,
        role: i % 2 ? "assistant" : "user",
        content: `message ${i}`,
      })),
    }
  }

  it("uses the rendered transcript scroll viewport as the image query container", async () => {
    const chat = useChatStore("graph_1")
    chat.messagesByTab = { kohaku: [] }
    const wrapper = mountPanel(chat)
    await flushPromises()

    const transcript = wrapper.findComponent({ name: "ChatTranscriptSection" })
    const viewport = transcript.get(".kt-transcript-viewport")
    expect(viewport.classes()).toContain("chat-messages-viewport")

    const source = readFileSync(fileURLToPath(import.meta.resolve("./ChatPanel.vue")), "utf8")
    const { descriptor } = parse(source, { filename: "ChatPanel.vue" })
    expect(descriptor.styles).toEqual(
      expect.arrayContaining([expect.objectContaining({ scoped: true, src: "./chat-panel.css" })]),
    )
    const cssSource = readFileSync(fileURLToPath(import.meta.resolve("./chat-panel.css")), "utf8")
    const { code, errors } = compileStyle({
      filename: "ChatPanel.vue",
      id: "data-v-chat-panel",
      source: cssSource,
      scoped: true,
    })
    expect(errors).toEqual([])
    expect(code).toMatch(
      /\[data-v-chat-panel\]\s+\.chat-messages-viewport\s*{[^}]*container-type:\s*size/s,
    )
  })

  it("keeps a later uniquely-id'd message mounted when an earlier message is removed", async () => {
    const chat = useChatStore("graph_1")
    seedMessages(chat, 3)
    const mounts = new Map()
    const MessageStub = defineComponent({
      props: {
        message: { type: Object, required: true },
        messageIdx: { type: Number, required: true },
      },
      setup(props) {
        const messageId = props.message.id
        const expanded = ref(false)
        onMounted(() => mounts.set(messageId, (mounts.get(messageId) || 0) + 1))
        return () =>
          h(
            "button",
            {
              class: "identity-stub",
              "data-index": props.messageIdx,
              "data-message-id": messageId,
              onClick: () => (expanded.value = !expanded.value),
            },
            expanded.value
              ? `expanded:${props.message.content}`
              : `collapsed:${props.message.content}`,
          )
      },
    })
    chat._instanceId = "graph_1"
    chat._instanceGraphId = "graph_1"
    chat.activeTab = "kohaku"
    chat.tabs = ["kohaku"]
    const wrapper = mount(ChatPanel, {
      props: {
        instance: {
          id: "graph_1",
          graph_id: "graph_1",
          creatures: [{ name: "kohaku", status: "idle" }],
        },
      },
      global: {
        provide: { chatStore: chat },
        stubs: {
          ChatMessage: MessageStub,
          SiteChip: true,
          StatusDot: true,
        },
      },
    })
    await flushPromises()
    const later = wrapper.get('[data-message-key="m_2"]')
    const laterNode = later.element
    await later.trigger("click")
    expect(later.text()).toBe("expanded:message 2")

    chat.messagesByTab.kohaku.splice(0, 1)
    await flushPromises()

    const retained = wrapper.get('[data-message-key="m_2"]')
    expect(retained.element).toBe(laterNode)
    expect(retained.attributes("data-index")).toBe("1")
    expect(retained.text()).toBe("expanded:message 2")
    expect(mounts.get("m_2")).toBe(1)
  })
})

describe("ChatPanel theme", () => {
  it("compiles composer colors onto the shell and menu in both themes", () => {
    const source = readFileSync(fileURLToPath(import.meta.resolve("./chat-panel.css")), "utf8")
    const { errors, rawResult } = compileStyle({
      filename: "ChatPanel.vue",
      id: "data-v-chat-panel",
      source,
      scoped: true,
    })
    expect(errors).toEqual([])
    const rules = new Map()
    rawResult.root.walkRules((rule) => {
      const declarations = Object.fromEntries(
        rule.nodes.filter((node) => node.type === "decl").map(({ prop, value }) => [prop, value]),
      )
      for (const selector of rule.selectors) {
        rules.set(selector, { ...rules.get(selector), ...declarations })
      }
    })
    expect(rules.get("html.dark .kt-chat-composer")).toMatchObject({
      "--kc-surface": "var(--kt-color-warm-800, #3a3632)",
      "--kc-border": "var(--kt-color-warm-700, #4a4540)",
    })
    expect(rules.get("[data-v-chat-panel] .kt-chat-composer")).toMatchObject({
      "--kc-surface": "var(--kt-color-warm-50, #f7f5f2)",
      "--kc-border": "var(--kt-color-warm-200, #e0dbd4)",
    })
    expect(rules.get("[data-v-chat-panel] .kt-chat-composer__shell")).toMatchObject({
      background: "var(--kc-surface)",
      "border-color": "var(--kc-border)",
    })
    expect(rules.get("[data-v-chat-panel] .kt-chat-composer__menu").background).toBe("white")
    expect(rules.get("html.dark .kt-chat-composer__menu").background).toBe(
      "var(--kt-color-warm-800, #3a3632)",
    )
  })

  it("colours the stop button coral and keeps send iolite", () => {
    const source = readFileSync(fileURLToPath(import.meta.resolve("./chat-panel.css")), "utf8")
    const stop = source.match(/\.kt-chat-composer__primary\.is-stop\)\s*\{([^}]*)\}/)?.[1] ?? ""
    expect(stop).toContain("var(--kc-coral)")
    const send = source.match(
      /\.kt-chat-composer__shell > \.kt-chat-composer__primary\)\s*\{([^}]*)\}/,
    )
    expect(send?.[1]).toContain("background: var(--kc-iolite)")
  })

  it("applies light and dark conversation tokens at the Studio transcript boundary", () => {
    const style = document.createElement("style")
    style.textContent = readFileSync(
      fileURLToPath(import.meta.resolve("../message/row/conversation-message.css")),
      "utf8",
    )
    document.head.append(style)
    const wasDark = document.documentElement.classList.contains("dark")
    const wrapper = mountChatPanel({
      props: { instance: { id: "graph_1", creatures: [] } },
      attachTo: document.body,
    })
    try {
      const transcript = wrapper.get(".kt-transcript-section").element
      for (const dark of [false, true, false]) {
        document.documentElement.classList.toggle("dark", dark)
        const computed = getComputedStyle(transcript)
        expect(computed.getPropertyValue("--kt-conversation-text")).toBe(
          dark ? "var(--kt-color-warm-200,#e0dbd4)" : "var(--kt-color-warm-700,#4a4540)",
        )
        expect(computed.getPropertyValue("--kt-conversation-muted")).toBe("var(--kg-muted,#655e57)")
        expect(computed.getPropertyValue("--kt-conversation-surface")).toBe(
          dark ? "var(--kt-color-warm-800,#3a3632)" : "var(--kt-color-warm-50,#f7f5f2)",
        )
      }
    } finally {
      wrapper.unmount()
      style.remove()
      document.documentElement.classList.toggle("dark", wasDark)
    }
  })
})
