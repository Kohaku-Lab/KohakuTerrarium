// Inline-editor DOM contract only; jsdom does not measure browser geometry.
import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h } from "vue"

import { providePearlHost } from "@/features/canvas/cards/pearlHost.js"
import ChatMessage from "@/features/chat/message/ChatMessage.vue"
import { useChatStore } from "@/features/chat/store/chat"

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

function mountEditing(pinia) {
  const store = useChatStore()
  const message = {
    role: "user",
    content: "original draft",
    turnIndex: 1,
    branchId: 1,
    latestBranch: 1,
    userPosition: 0,
  }
  store.messagesByTab.main = [message]
  store.activeTab = "main"
  return mount(ChatMessage, {
    props: { message, messageIdx: 0, tabId: "main" },
    global: {
      plugins: [pinia],
      stubs: {
        MarkdownRenderer: true,
        ToolCallBlock: true,
        ToolBatchGroup: true,
        UIEventBlock: true,
        ContentParts: true,
      },
    },
  })
}

describe("MessageRow app on the canvas", () => {
  const message = {
    role: "widget",
    eventId: "w1",
    renderer: "kt.app",
    surface: "canvas",
    title: "Plan",
    spec: {},
    state: {},
  }

  function mountHost(pearl, { deleted = false, cards = [], surface = "canvas" } = {}) {
    setActivePinia(createPinia())
    useChatStore().messagesByTab.main = cards
    const Host = defineComponent({
      setup() {
        if (pearl !== undefined)
          providePearlHost({
            creatureOf: () => "alice",
            store: { find: () => pearl, isDeleted: () => deleted },
            open: vi.fn(),
          })
        return () =>
          h(ChatMessage, { message: { ...message, surface }, messageIdx: 0, tabId: "main" })
      },
    })
    return mount(Host, { global: { stubs: { WidgetBlock: true } } })
  }
  function mountRow(pearl, options) {
    const wrapper = mountHost(pearl, options)
    return [
      wrapper.find("widget-block-stub").exists(),
      wrapper.find("[data-test='pearl-card']").exists(),
    ]
  }
  const pearl = (recorded) => {
    const version = { version_id: "v1", ids: ["v1"], number: 1, title: "Plan", recorded }
    return { pearl_id: "w1", versions: [version], latest: version }
  }

  it("leaves it to the version cards, or draws one card for an older session", () => {
    expect(mountRow(pearl(true))).toEqual([false, false])
    expect(mountRow(pearl(false))).toEqual([false, true])
  })

  it("leaves the app's own card on its last version without a card when a newer one is recorded", () => {
    const versions = [1, 2, 3].map((number) => ({
      version_id: `v${number}`,
      ids: [`v${number}`],
      number,
      title: `Plan ${number}`,
      recorded: number === 3,
    }))
    const wrapper = mountHost({ pearl_id: "w1", versions, latest: versions[2] })
    expect(wrapper.find("[data-test='pearl-card'] b").text()).toBe("Plan 2")
  })

  it("says once that a page was deleted instead of running it", () => {
    const cards = [{ role: "pearl", pearlId: "w1", versionId: "v1" }]
    expect(mountRow(null, { deleted: true })).toEqual([false, true])
    expect(mountRow(null, { deleted: true, cards })).toEqual([false, false])
    // The card of a page drawn in the conversation is only for its later versions.
    expect(mountRow(null, { deleted: true, cards, surface: "chat" })).toEqual([false, true])
  })

  it("keeps the widget where nothing lists pearls", () => {
    expect(mountRow(null)).toEqual([true, false])
    expect(mountRow(undefined)).toEqual([true, false])
  })
})

describe("MessageRow inline editor narrow-layout contract", () => {
  let pinia

  beforeEach(() => {
    Object.defineProperty(window, "localStorage", {
      configurable: true,
      value: { getItem: vi.fn(() => null), setItem: vi.fn(), removeItem: vi.fn() },
    })
    pinia = createPinia()
    setActivePinia(pinia)
  })

  it("nests the attach actions and textarea in the size-container form row", async () => {
    const wrapper = mountEditing(pinia)
    await wrapper.get('[aria-label="Edit and rerun message"]').trigger("click")

    const form = wrapper.get(".message-edit-form")
    const row = wrapper.get(".message-edit-input-row")
    const attach = wrapper.get(".message-edit-attach")
    const textarea = wrapper.get("textarea.message-edit-inline")

    // The form is the containment root for the responsive rule; the row is
    // its child, and the attach group + textarea are siblings inside the row.
    expect(form.element.contains(row.element)).toBe(true)
    expect(attach.element.parentElement).toBe(row.element)
    expect(textarea.element.parentElement).toBe(row.element)
    expect(textarea.element.classList.contains("message-edit-textarea")).toBe(true)

    // The two action buttons live in the attach group (never inline with the
    // textarea as separate row children).
    expect(attach.findAll("button").length).toBeGreaterThanOrEqual(2)
    expect(row.findAll(":scope > textarea").length).toBe(1)
  })
})

describe("a turn made by a typed skill", () => {
  it("shows the typed line, and the instructions on request", async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const wrapper = mount(ChatMessage, {
      props: {
        message: {
          id: "u1",
          role: "user",
          content:
            'Please follow the "tidy" skill:\n\nLook at the diff.\n\nArguments the user provided: now',
        },
        messageIdx: 0,
        tabId: "main",
      },
      global: {
        plugins: [pinia],
        stubs: { MarkdownRenderer: { props: ["content"], template: "<p>{{ content }}</p>" } },
      },
    })
    const row = wrapper.get('[data-test="skill-turn"]')
    expect(row.text()).toContain("/tidy now")
    expect(row.text()).not.toContain("Look at the diff.")
    await row.get("button").trigger("click")
    expect(row.text()).toContain("Look at the diff.")
    wrapper.unmount()
  })
})
