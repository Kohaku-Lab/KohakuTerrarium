import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import ChatMessage from "./ChatMessage.vue"
import { _replayEvents, useChatStore } from "@/features/chat/store/chat"

vi.mock("@/features/chat/composer/chatAttachments", async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    formatBytes: (size) => String(size),
    MAX_ATTACHMENT_BYTES: 10_000,
    MAX_IMAGE_BYTES: 10_000,
  }
})

function mountMessage(store, pinia) {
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

function goodErrorGoodEvents({ partial = false } = {}) {
  let id = 0
  const next = () => ++id
  const branch = (branchId, body) => [
    { type: "user_input", content: "hi", event_id: next(), turn_index: 1, branch_id: branchId },
    { type: "user_message", content: "hi", event_id: next(), turn_index: 1, branch_id: branchId },
    { type: "processing_start", event_id: next(), turn_index: 1, branch_id: branchId },
    ...body(branchId),
    { type: "processing_end", event_id: next(), turn_index: 1, branch_id: branchId },
  ]
  const textEvent = (content, branchId) => ({
    type: "text_chunk",
    content,
    chunk_seq: 0,
    event_id: next(),
    turn_index: 1,
    branch_id: branchId,
  })
  return [
    ...branch(1, (b) => [textEvent("good1", b)]),
    ...branch(2, (b) => [
      ...(partial ? [textEvent("partial", b)] : []),
      {
        type: "processing_error",
        error_type: "APIError",
        error: "boom",
        event_id: next(),
        turn_index: 1,
        branch_id: b,
      },
    ]),
    ...branch(3, (b) => [textEvent("good3", b)]),
  ]
}

const messageStubs = {
  MarkdownRenderer: true,
  ToolCallBlock: true,
  ToolCallBatch: true,
  UIEventBlock: true,
}

function mountTranscriptMessage(pinia, message, messageIdx = 0) {
  return mount(ChatMessage, {
    props: { message, messageIdx, tabId: "main" },
    global: { plugins: [pinia], stubs: messageStubs },
  })
}

function mountAssistantParts(store, pinia, parts) {
  const message = { id: "a1", role: "assistant", parts }
  store.messagesByTab.main = [message]
  store.activeTab = "main"
  return mount(ChatMessage, {
    props: { message, messageIdx: 0, tabId: "main" },
    global: {
      plugins: [pinia],
      stubs: {
        MarkdownRenderer: true,
        ToolCallBlock: true,
        ToolCallBatch: true,
        UIEventBlock: true,
      },
    },
  })
}

describe("ChatMessage branch operations", () => {
  let pinia

  beforeEach(() => {
    Object.defineProperty(window, "localStorage", {
      configurable: true,
      value: {
        getItem: vi.fn(() => null),
        setItem: vi.fn(),
        removeItem: vi.fn(),
      },
    })
    pinia = createPinia()
    setActivePinia(pinia)
  })

  it("renders a bounded reasoning preview and mounts the full text only while expanded", async () => {
    const store = useChatStore()
    const longReasoning = "think ".repeat(100)
    const message = {
      id: "a1",
      role: "assistant",
      parts: [
        {
          type: "reasoning",
          id: "r1",
          source: "reasoning_content",
          text: longReasoning,
          signature: "sig",
        },
        { type: "text", id: "t1", content: "answer" },
      ],
    }
    store.messagesByTab.main = [message]
    store.activeTab = "main"
    const wrapper = mount(ChatMessage, {
      props: { message, messageIdx: 0, tabId: "main" },
      global: {
        plugins: [pinia],
        stubs: {
          MarkdownRenderer: true,
          ToolCallBlock: true,
          ToolCallBatch: true,
          UIEventBlock: true,
        },
      },
    })

    const reasoning = wrapper.get("details")
    const summary = reasoning.get("summary")
    expect(summary.classes()).not.toContain("flex")
    expect(summary.get(".reasoning-summary-row").classes()).toContain("inline-flex")
    expect(summary.get(".reasoning-preview").classes()).toContain("truncate")
    expect(reasoning.get(".reasoning-preview").text()).toBe(`${longReasoning.slice(0, 240)}…`)
    expect(reasoning.find(".reasoning-full").exists()).toBe(false)

    reasoning.element.open = true
    await reasoning.trigger("toggle")
    expect(reasoning.get(".reasoning-full").text()).toBe(`${longReasoning}\n[signature: sig]`)

    reasoning.element.open = false
    await reasoning.trigger("toggle")
    expect(reasoning.find(".reasoning-full").exists()).toBe(false)
  })

  it("does not mount prototype-named reasoning before expansion", async () => {
    const store = useChatStore()
    const message = {
      id: "a1",
      role: "assistant",
      parts: [{ type: "reasoning", id: "constructor", source: "reasoning", text: "private" }],
    }
    store.messagesByTab.main = [message]
    store.activeTab = "main"
    const wrapper = mount(ChatMessage, {
      props: { message, messageIdx: 0, tabId: "main" },
      global: {
        plugins: [pinia],
        stubs: {
          MarkdownRenderer: true,
          ToolCallBlock: true,
          ToolCallBatch: true,
          UIEventBlock: true,
        },
      },
    })

    const reasoning = wrapper.get("details")
    expect(reasoning.find(".reasoning-full").exists()).toBe(false)
    reasoning.element.open = true
    await reasoning.trigger("toggle")
    expect(reasoning.get(".reasoning-full").text()).toBe("private")
  })

  it("does not split a surrogate pair at the preview boundary", () => {
    const store = useChatStore()
    const text = `${"a".repeat(239)}😀tail`
    const message = {
      id: "a1",
      role: "assistant",
      parts: [{ type: "reasoning", id: "r1", source: "reasoning", text }],
    }
    store.messagesByTab.main = [message]
    store.activeTab = "main"
    const wrapper = mount(ChatMessage, {
      props: { message, messageIdx: 0, tabId: "main" },
      global: {
        plugins: [pinia],
        stubs: {
          MarkdownRenderer: true,
          ToolCallBlock: true,
          ToolCallBatch: true,
          UIEventBlock: true,
        },
      },
    })

    expect(wrapper.get(".reasoning-preview").text()).toBe(`${"a".repeat(239)}…`)
  })

  it("preserves signature-only reasoning when expanded", async () => {
    const store = useChatStore()
    const message = {
      id: "a1",
      role: "assistant",
      parts: [{ type: "reasoning", id: "r1", source: "reasoning", text: "", signature: "sig" }],
    }
    store.messagesByTab.main = [message]
    store.activeTab = "main"
    const wrapper = mount(ChatMessage, {
      props: { message, messageIdx: 0, tabId: "main" },
      global: {
        plugins: [pinia],
        stubs: {
          MarkdownRenderer: true,
          ToolCallBlock: true,
          ToolCallBatch: true,
          UIEventBlock: true,
        },
      },
    })

    const reasoning = wrapper.get("details")
    reasoning.element.open = true
    await reasoning.trigger("toggle")

    expect(reasoning.get(".reasoning-full").text()).toBe("[signature: sig]")
  })

  it("keeps Save & Rerun bound to the message tab after the active tab changes", async () => {
    const store = useChatStore()
    store._instanceId = "instance"
    const editSpy = vi.spyOn(store, "editMessage").mockResolvedValue({ ok: true })
    const wrapper = mountMessage(store, pinia)

    await wrapper.get('[aria-label="Edit and rerun message"]').trigger("click")
    store.activeTab = "other"
    await wrapper.get("textarea").setValue("updated draft")
    await wrapper.get('[aria-label="Save and rerun"]').trigger("click")

    expect(editSpy).toHaveBeenCalledWith(
      0,
      [{ type: "text", text: "updated draft" }],
      expect.objectContaining({ tabId: "main" }),
    )
  })

  it("keeps the editor mounted and disabled until Save & Rerun is accepted", async () => {
    const store = useChatStore()
    store._instanceId = "instance"
    let resolveEdit
    store.editMessage = vi.fn(
      () =>
        new Promise((resolve) => {
          resolveEdit = resolve
        }),
    )
    const wrapper = mountMessage(store, pinia)

    await wrapper.get('[aria-label="Edit and rerun message"]').trigger("click")
    const textarea = wrapper.get("textarea")
    await textarea.setValue("updated draft")
    await wrapper.get('[aria-label="Save and rerun"]').trigger("click")

    expect(wrapper.get("textarea").attributes("disabled")).toBeDefined()
    expect(wrapper.text()).toContain("Starting")
    resolveEdit({ ok: true })
    await vi.waitFor(() => expect(wrapper.find("textarea").exists()).toBe(false))
  })

  it("disables branch controls only for the active tab operation", async () => {
    const store = useChatStore()
    store._instanceId = "instance"
    const wrapper = mountMessage(store, pinia)
    store.branchOperationByTab.main = { type: "edit", phase: "starting" }
    await wrapper.vm.$nextTick()
    expect(
      wrapper.get('[aria-label="Edit and rerun message"]').attributes("disabled"),
    ).toBeDefined()

    store.branchOperationByTab.main = null
    store.branchOperationByTab.other = { type: "regenerate", phase: "starting" }
    await wrapper.vm.$nextTick()
    expect(
      wrapper.get('[aria-label="Edit and rerun message"]').attributes("disabled"),
    ).toBeUndefined()

    await wrapper.setProps({ tabId: "other" })
    await wrapper.vm.$nextTick()
    expect(
      wrapper.get('[aria-label="Edit and rerun message"]').attributes("disabled"),
    ).toBeDefined()
  })

  it("preserves and refocuses the editor while showing a rejected operation error", async () => {
    const store = useChatStore()
    store._instanceId = "instance"
    store.editMessage = vi.fn().mockResolvedValue({ ok: false, error: "branch collision" })
    const wrapper = mountMessage(store, pinia)
    document.body.appendChild(wrapper.element)

    await wrapper.get('[aria-label="Edit and rerun message"]').trigger("click")
    const textarea = wrapper.get("textarea")
    await textarea.setValue("keep this draft")
    await wrapper.get('[aria-label="Save and rerun"]').trigger("click")

    await vi.waitFor(() => expect(wrapper.text()).toContain("branch collision"))
    expect(wrapper.get("textarea").element.value).toBe("keep this draft")
    expect(document.activeElement).toBe(wrapper.get("textarea").element)
  })

  it("resolves file:// media parts through the host media route via renderContentPart", () => {
    const wrapper = mountAssistantParts(useChatStore(), pinia, [
      { type: "image_url", id: "img1", image_url: { url: "file:///tmp/looked at.png" } },
    ])

    const img = wrapper.get("img")
    expect(img.classes()).toContain("kt-conversation-image")
    expect(img.attributes("src")).toBe(
      `/api/files/raw?path=${encodeURIComponent("/tmp/looked at.png")}`,
    )
  })

  it("keeps session artifact image refs on the shared inline-image layout", () => {
    const wrapper = mountAssistantParts(useChatStore(), pinia, [
      { type: "image_url", id: "img2", image_url: { url: "/api/sessions/s1/artifacts/pic.png" } },
    ])

    const img = wrapper.get("img")
    expect(img.classes()).toContain("kt-conversation-image")
    expect(img.attributes("src")).toBe("/api/sessions/s1/artifacts/pic.png")
  })

  it("drops non-displayable media refs without rendering an img", () => {
    const wrapper = mountAssistantParts(useChatStore(), pinia, [
      { type: "image_url", id: "img3", image_url: { url: "javascript:alert(1)" } },
    ])

    expect(wrapper.find("img").exists()).toBe(false)
  })

  it("saves an unedited multimodal row as the original ordered parts", async () => {
    const store = useChatStore()
    store._instanceId = "instance"
    const original = [
      {
        type: "image_url",
        image_url: { url: "file:///tmp/a.png" },
        meta: { source_name: "a.png" },
      },
      { type: "text", text: "caption", extra: { keep: true } },
      { type: "file", file: { name: "note.txt", path: "/workspace/note.txt" } },
    ]
    const message = {
      role: "user",
      content: original,
      contentParts: original,
      turnIndex: 1,
      branchId: 1,
      latestBranch: 1,
      userPosition: 0,
    }
    store.messagesByTab.main = [message]
    store.activeTab = "main"
    const editSpy = vi.spyOn(store, "editMessage").mockResolvedValue({ ok: true })
    const wrapper = mount(ChatMessage, {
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

    await wrapper.get('[aria-label="Edit and rerun message"]').trigger("click")
    await wrapper.get('[aria-label="Save and rerun"]').trigger("click")

    expect(editSpy).toHaveBeenCalledWith(0, original, expect.objectContaining({ tabId: "main" }))
    expect(original[1].text).toBe("caption")
  })

  it("shows the regen navigator on an error branch and switches to a sibling branch", async () => {
    const store = useChatStore()
    store._instanceId = "instance"
    const { messages } = _replayEvents([], goodErrorGoodEvents(), { 1: 2 })
    const errorIdx = messages.findIndex((m) => m.role === "error")
    expect(errorIdx).toBeGreaterThanOrEqual(0)
    const error = messages[errorIdx]
    store.messagesByTab.main = messages
    store.activeTab = "main"
    const selectSpy = vi.spyOn(store, "selectBranch").mockReturnValue(true)
    const wrapper = mountTranscriptMessage(pinia, error, errorIdx)

    expect(wrapper.text()).toContain("APIError")
    const toolbar = wrapper.get(".group.relative > .hover-only-action.chat-msg-actions--left")
    expect(toolbar.text()).toContain("2/3")
    expect(wrapper.get(".is-error").find(".msg-action-btn").exists()).toBe(false)
    const retry = vi.spyOn(store, "regenerateLastResponse").mockResolvedValue(true)
    await toolbar.get('[aria-label="Regenerate response"]').trigger("click")
    expect(retry).toHaveBeenCalledWith({ turnIndex: 1, tabId: "main" })
    const writeText = vi.fn().mockResolvedValue(undefined)
    vi.stubGlobal("navigator", { clipboard: { writeText } })
    try {
      await toolbar.get('[aria-label="Copy response"]').trigger("click")
      expect(writeText).toHaveBeenCalledWith("boom")
    } finally {
      vi.unstubAllGlobals()
    }
    await toolbar.get('[aria-label="Previous regen"]').trigger("click")
    expect(selectSpy).toHaveBeenLastCalledWith(1, 1, "main")
    await wrapper.get('[aria-label="Next regen"]').trigger("click")
    expect(selectSpy).toHaveBeenLastCalledWith(1, 3, "main")
  })

  it.each([false, true])("keeps one toolbar for a live failure (partial: %s)", (partial) => {
    const store = useChatStore()
    store._instanceId = "instance"
    store.activeTab = "main"
    store.messagesByTab.main = [{ role: "user", content: "hi" }]
    const messages = store.messagesByTab.main
    const assistant = store._ensureAssistantMsg(messages)
    if (partial) assistant.parts.push({ type: "text", content: "partial" })
    messages.push({ role: "trigger" })
    store._handleActivity("main", {
      activity_type: "processing_error",
      error: "boom",
      turn_index: 1,
    })
    const error = messages.at(-1)
    expect(error.role).toBe("error")
    for (const row of [assistant, error]) {
      const wrapper = mountTranscriptMessage(pinia, row, messages.indexOf(row))
      expect(wrapper.find('[aria-label="Copy response"]').exists()).toBe(
        row === (partial ? assistant : error),
      )
      expect(wrapper.find('[aria-label="Regenerate response"]').exists()).toBe(
        row === (partial ? assistant : error),
      )
    }
  })

  it("has no buttons on a row whose answer goes on, and copies the whole answer at its end", async () => {
    const store = useChatStore()
    store._instanceId = "instance"
    store.activeTab = "main"
    const says = (id, content) => ({
      id,
      role: "assistant",
      turnIndex: 1,
      parts: [{ type: "text", content }],
    })
    store.messagesByTab.main = [
      { id: "u", role: "user", content: "hi" },
      says("a", "One."),
      says("b", "Two."),
    ]
    const [, first, last] = store.messagesByTab.main

    const begins = mountTranscriptMessage(pinia, first, 1)
    expect(begins.find(".chat-msg-actions").exists()).toBe(true)
    await begins.setProps({ endsAnswer: false })
    expect(begins.find(".chat-msg-actions").exists()).toBe(false)

    const writeText = vi.fn().mockResolvedValue(undefined)
    vi.stubGlobal("navigator", { clipboard: { writeText } })
    try {
      await mountTranscriptMessage(pinia, last, 2)
        .get('[aria-label="Copy response"]')
        .trigger("click")
      expect(writeText).toHaveBeenCalledWith("One.\n\nTwo.")
    } finally {
      vi.unstubAllGlobals()
    }
  })

  it("asks for the buttons of a user's message with a tap on it, but not on a link in it", async () => {
    const store = useChatStore()
    store._instanceId = "instance"
    store.activeTab = "main"
    store.messagesByTab.main = [{ id: "u", role: "user", content: "hi" }]
    const row = mountTranscriptMessage(pinia, store.messagesByTab.main[0], 0)
    const quiet = () => row.get(".chat-msg-actions").classes("is-quiet")
    const bubble = row.get(".kt-conversation-user-bubble")
    expect(quiet()).toBe(true)
    await bubble.trigger("click")
    expect(quiet()).toBe(false)
    await bubble.trigger("click")
    expect(quiet()).toBe(true)
    bubble.element.append(document.createElement("a"))
    await bubble.get("a").trigger("click")
    expect(quiet()).toBe(true)
  })

  it("does not duplicate the regen navigator on an error after partial output", () => {
    const store = useChatStore()
    store._instanceId = "instance"
    const { messages } = _replayEvents([], goodErrorGoodEvents({ partial: true }), { 1: 2 })
    const assistant = messages.find((m) => m.role === "assistant")
    const error = messages.find((m) => m.role === "error")
    store.messagesByTab.main = messages
    store.activeTab = "main"

    expect(assistant.parts.map((part) => part.content).join("")).toBe("partial")
    const assistantWrapper = mountTranscriptMessage(pinia, assistant)
    expect(assistantWrapper.findAll('[aria-label="Previous regen"]')).toHaveLength(1)
    expect(assistantWrapper.findAll('[aria-label="Next regen"]')).toHaveLength(1)
    const errorWrapper = mountTranscriptMessage(pinia, error, 1)
    expect(errorWrapper.text()).toContain("APIError")
    expect(errorWrapper.find(".chat-msg-actions").exists()).toBe(false)
    expect(errorWrapper.find('[aria-label="Previous regen"]').exists()).toBe(false)
    expect(errorWrapper.find('[aria-label="Next regen"]').exists()).toBe(false)
  })
})
