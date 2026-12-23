// Real-row UI for order-preserving inline edits: replace by original index,
// append new attachments, and disable merged multi-text editing.
import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { nextTick } from "vue"

import ChatMessage from "@/features/chat/message/ChatMessage.vue"
import { useChatStore } from "@/features/chat/store/chat"

function file(name, type, content) {
  return new File([content], name, { type })
}

function mountUser(pinia, content) {
  const store = useChatStore()
  store._instanceId = "instance"
  const message = {
    id: "m1",
    role: "user",
    content,
    contentParts: content,
    turnIndex: 1,
    branchId: 1,
    latestBranch: 1,
    userPosition: 0,
    locator: { eventId: 1, turnIndex: 1, branchId: 1 },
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
        ToolBatchGroup: true,
        UIEventBlock: true,
        ContentParts: true,
      },
    },
  })
  return { wrapper, store, message }
}

describe("MessageRow order-preserving inline editor", () => {
  let pinia

  beforeEach(() => {
    Object.defineProperty(window, "localStorage", {
      configurable: true,
      value: { getItem: vi.fn(() => null), setItem: vi.fn(), removeItem: vi.fn() },
    })
    pinia = createPinia()
    setActivePinia(pinia)
  })

  it("offers replace on the current attachment and appends a new file at the end", async () => {
    const original = [
      {
        type: "image_url",
        image_url: { url: "file:///tmp/a.png" },
        meta: { source_name: "dup.png" },
      },
      { type: "text", text: "caption", extension: { nested: [{ value: "original" }] } },
      { type: "file", file: { name: "dup.png", path: "/workspace/dup.png" } },
    ]
    const { wrapper, store } = mountUser(pinia, original)
    const editSpy = vi.spyOn(store, "editMessage").mockResolvedValue({ ok: true })
    await wrapper.get('[aria-label="Edit and rerun message"]').trigger("click")

    const chips = wrapper.findAll(".message-edit-attachment")
    expect(chips).toHaveLength(2)
    expect(wrapper.get('[aria-label="Replace dup.png"]').exists()).toBe(true)
    expect(wrapper.findAll('[aria-label^="Replace "]')).toHaveLength(2)

    const replaceInput = wrapper.get('input[data-edit-target="0"]')
    Object.defineProperty(replaceInput.element, "files", {
      value: [file("replaced.png", "image/png", "NEW")],
    })
    await replaceInput.trigger("change")

    const addInput = wrapper.get('input[data-edit-role="add-file"]')
    Object.defineProperty(addInput.element, "files", {
      value: [file("extra.txt", "text/plain", "TAIL")],
    })
    await addInput.trigger("change")
    await wrapper.get("textarea.message-edit-inline").setValue("changed caption")
    await wrapper.get('[aria-label="Save and rerun"]').trigger("click")

    await vi.waitFor(() => expect(editSpy).toHaveBeenCalledTimes(1))
    const payload = editSpy.mock.calls[0][1]
    expect(payload.map((part) => part.type)).toEqual(["image_url", "text", "file", "file"])
    expect(payload[0].meta.source_name).toBe("replaced.png")
    expect(payload[2].file.path).toBe("/workspace/dup.png")
    expect(payload[3].file.content).toBe("TAIL")
    expect(original[0].meta.source_name).toBe("dup.png")
    expect(payload[1].text).toBe("changed caption")
    payload[1].extension.nested[0].value = "output mutation"
    expect(original[1].text).toBe("caption")
    expect(original[1].extension.nested[0].value).toBe("original")
    expect(store.messagesByTab.main[0].contentParts[1].extension.nested[0].value).toBe("original")
  })

  it("keeps a merged multi-text textarea read-only with a visible explanation", async () => {
    const original = [
      { type: "text", text: "one" },
      { type: "file", file: { name: "a.txt", path: "/a.txt" } },
      { type: "text", text: "two" },
    ]
    const { wrapper, store } = mountUser(pinia, original)
    const editSpy = vi.spyOn(store, "editMessage").mockResolvedValue({ ok: true })
    await wrapper.get('[aria-label="Edit and rerun message"]').trigger("click")

    const textarea = wrapper.get("textarea.message-edit-inline")
    expect(textarea.attributes("readonly")).toBeDefined()
    expect(wrapper.get('[data-testid="edit-text-restricted"]').text()).toMatch(/merged text/i)
    expect(textarea.element.value).toBe("one\ntwo")
    await wrapper.get('[aria-label="Remove a.txt"]').trigger("click")
    await wrapper.get('[aria-label="Save and rerun"]').trigger("click")
    await vi.waitFor(() => expect(editSpy).toHaveBeenCalledTimes(1))
    expect(editSpy.mock.calls[0][1]).toEqual([
      { type: "text", text: "one" },
      { type: "text", text: "two" },
    ])
    expect(original).toEqual([
      { type: "text", text: "one" },
      { type: "file", file: { name: "a.txt", path: "/a.txt" } },
      { type: "text", text: "two" },
    ])
  })

  it("shows a visible error instead of saving a read-only multi-text deletion that rebinds [[file:1]]", async () => {
    const original = [
      { type: "text", text: "keep" },
      { type: "file", file: { name: "dup.txt", path: "/workspace/a.txt", content: "FILE-A" } },
      { type: "text", text: "see [[file:1]]" },
      { type: "file", file: { name: "dup.txt", path: "/workspace/b.txt", content: "FILE-B" } },
      { type: "file", file: { name: "dup.txt", path: "/workspace/c.txt", content: "FILE-C" } },
    ]
    const { wrapper, store } = mountUser(pinia, original)
    const editSpy = vi.spyOn(store, "editMessage").mockResolvedValue({ ok: true })
    await wrapper.get('[aria-label="Edit and rerun message"]').trigger("click")
    expect(wrapper.get("textarea.message-edit-inline").attributes("readonly")).toBeDefined()
    await wrapper.get('[aria-label="Remove dup.txt"]').trigger("click")
    await wrapper.get('[aria-label="Save and rerun"]').trigger("click")
    await vi.waitFor(() =>
      expect(wrapper.get('[role="alert"]').text()).toMatch(/numeric file reference|placeholder/i),
    )
    expect(editSpy).not.toHaveBeenCalled()
    expect(original[2].text).toBe("see [[file:1]]")
    expect(original[1].file.content).toBe("FILE-A")
  })

  it("saves replacing the referenced same-name file without rewriting readonly text", async () => {
    const original = [
      { type: "text", text: "keep" },
      { type: "file", file: { name: "dup.txt", path: "/workspace/a.txt", content: "FILE-A" } },
      { type: "text", text: "see [[file:1]]" },
      { type: "file", file: { name: "dup.txt", path: "/workspace/b.txt", content: "FILE-B" } },
      { type: "file", file: { name: "dup.txt", path: "/workspace/c.txt", content: "FILE-C" } },
    ]
    const { wrapper, store } = mountUser(pinia, original)
    const editSpy = vi.spyOn(store, "editMessage").mockResolvedValue({ ok: true })
    await wrapper.get('[aria-label="Edit and rerun message"]').trigger("click")
    const replaceInput = wrapper.get('input[data-edit-target="1"]')
    Object.defineProperty(replaceInput.element, "files", {
      value: [file("dup.txt", "text/plain", "FILE-B2")],
    })
    await replaceInput.trigger("change")
    await wrapper.get('[aria-label="Save and rerun"]').trigger("click")
    await vi.waitFor(() => expect(editSpy).toHaveBeenCalledTimes(1))
    const payload = editSpy.mock.calls[0][1]
    expect(payload.map((part) => part.type)).toEqual(["text", "file", "text", "file", "file"])
    expect(payload[2].text).toBe("see [[file:1]]")
    expect(payload[3].file.content).toBe("FILE-B2")
    expect(original[3].file.content).toBe("FILE-B")
  })
})

describe("MessageRow history-edit capability gating", () => {
  let pinia

  beforeEach(() => {
    Object.defineProperty(window, "localStorage", {
      configurable: true,
      value: { getItem: vi.fn(() => null), setItem: vi.fn(), removeItem: vi.fn() },
    })
    pinia = createPinia()
    setActivePinia(pinia)
  })

  function mountUserMessage() {
    const store = useChatStore()
    store._instanceId = "instance"
    store.tabs = ["main", "harness"]
    const message = {
      id: "m1",
      role: "user",
      content: "hello",
      contentParts: [{ type: "text", text: "hello" }],
      turnIndex: 1,
      branchId: 1,
      latestBranch: 1,
      userPosition: 0,
      locator: { eventId: 1, turnIndex: 1, branchId: 1 },
    }
    store.messagesByTab.main = [message]
    store.messagesByTab.harness = [message]
    store.activeTab = "main"
    const wrapper = mount(ChatMessage, {
      props: { message, messageIdx: 0, tabId: "harness" },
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
    return { wrapper, store }
  }

  it("hides edit & rerun / regenerate when history_edit === false", async () => {
    const { wrapper, store } = mountUserMessage()
    store.capabilitiesByTab = { harness: { history_edit: false } }
    await nextTick()
    expect(wrapper.find('[aria-label="Edit and rerun message"]').exists()).toBe(false)
    // Read-only affordances stay available.
    expect(wrapper.find('[aria-label="Copy message"]').exists()).toBe(true)
  })

  it("shows edit & rerun / regenerate when capabilities are missing", async () => {
    const { wrapper, store } = mountUserMessage()
    store.capabilitiesByTab = {}
    await nextTick()
    expect(wrapper.find('[aria-label="Edit and rerun message"]').exists()).toBe(true)
  })

  it("shows edit & rerun / regenerate when history_edit is true", async () => {
    const { wrapper, store } = mountUserMessage()
    store.capabilitiesByTab = { harness: { history_edit: true } }
    await nextTick()
    expect(wrapper.find('[aria-label="Edit and rerun message"]').exists()).toBe(true)
  })

  it("hides regenerate on assistant rows when history_edit === false", async () => {
    const store = useChatStore()
    store._instanceId = "instance"
    store.tabs = ["harness"]
    const message = {
      id: "a1",
      role: "assistant",
      parts: [{ type: "text", text: "answer" }],
      turnIndex: 1,
      branchId: 1,
    }
    store.messagesByTab.harness = [message]
    store.activeTab = "harness"
    const wrapper = mount(ChatMessage, {
      props: { message, messageIdx: 0, tabId: "harness" },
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
    store.capabilitiesByTab = { harness: { history_edit: false } }
    await nextTick()
    expect(wrapper.find('[aria-label="Regenerate response"]').exists()).toBe(false)
    expect(wrapper.find('[aria-label="Copy response"]').exists()).toBe(true)

    store.capabilitiesByTab = {}
    await nextTick()
    expect(wrapper.find('[aria-label="Regenerate response"]').exists()).toBe(true)
  })

  it("still shows edit & rerun when the injected chatStore lacks the getter", async () => {
    const store = useChatStore()
    store._instanceId = "instance"
    store.tabs = ["harness"]
    const message = {
      id: "m1",
      role: "user",
      content: "hello",
      contentParts: [{ type: "text", text: "hello" }],
      turnIndex: 1,
      branchId: 1,
      latestBranch: 1,
      userPosition: 0,
      locator: { eventId: 1, turnIndex: 1, branchId: 1 },
    }
    store.messagesByTab.harness = [message]
    store.activeTab = "harness"
    // External hosts inject a bare-ish store: no historyEditSupported
    // getter, so the row must fall back to showing history-edit
    // affordances. Use the real store object minus the getter.
    const realStore = useChatStore()
    realStore.messagesByTab.harness = [message]
    realStore.activeTab = "harness"
    const injectedStore = { ...realStore }
    delete injectedStore.historyEditSupported
    const wrapper = mount(ChatMessage, {
      props: { message, messageIdx: 0, tabId: "harness" },
      global: {
        plugins: [pinia],
        provide: { chatStore: injectedStore },
        stubs: {
          MarkdownRenderer: true,
          ToolCallBlock: true,
          ToolBatchGroup: true,
          UIEventBlock: true,
          ContentParts: true,
        },
      },
    })
    await nextTick()
    expect(wrapper.find('[aria-label="Edit and rerun message"]').exists()).toBe(true)
  })
})

describe("MessageRow waiting-phase feedback", () => {
  let pinia

  beforeEach(() => {
    Object.defineProperty(window, "localStorage", {
      configurable: true,
      value: { getItem: vi.fn(() => null), setItem: vi.fn(), removeItem: vi.fn() },
    })
    pinia = createPinia()
    setActivePinia(pinia)
  })

  const STUBS = {
    MarkdownRenderer: true,
    ToolCallBlock: true,
    ToolBatchGroup: true,
    UIEventBlock: true,
    ContentParts: true,
  }

  function mountRow(store) {
    return mount(ChatMessage, {
      props: { message: store.messagesByTab.harness[0], messageIdx: 0, tabId: "harness" },
      global: {
        plugins: [pinia],
        stubs: STUBS,
      },
    })
  }

  function seedStore(phase, turnIndex = 1) {
    const store = useChatStore()
    store._instanceId = "instance"
    store.tabs = ["harness"]
    const message = {
      id: "m1",
      role: "user",
      content: "hello",
      contentParts: [{ type: "text", text: "hello" }],
      turnIndex: 1,
      branchId: 1,
      latestBranch: 1,
      userPosition: 0,
      locator: { eventId: 1, turnIndex: 1, branchId: 1 },
    }
    const second = {
      id: "m2",
      role: "user",
      content: "hello again",
      contentParts: [{ type: "text", text: "hello again" }],
      turnIndex: 2,
      branchId: 1,
      latestBranch: 1,
      userPosition: 1,
      locator: { eventId: 2, turnIndex: 2, branchId: 1 },
    }
    store.messagesByTab.harness = [message, second]
    store.activeTab = "harness"
    store.branchOperationByTab = phase ? { harness: { type: "edit", phase, turnIndex } } : {}
    return { store, message, second }
  }

  it("shows the stopping label while the request waits out a streaming turn", async () => {
    const { store } = seedStore("stopping")
    const wrapper = mountRow(store)
    await nextTick()
    expect(wrapper.find('[data-testid="branch-waiting-phase"]').text()).toContain(
      "Stopping the current reply",
    )
    expect(wrapper.find('[data-testid="stop-waiting"]').exists()).toBe(false)
  })

  it("renders no compaction waiting line while a compaction runs in the tab", async () => {
    // Editing during compaction is invisible by design: the backend
    // cancels the compaction (or waits out the sub-second splice) and
    // proceeds, so the row must not offer a compaction wait or a stop
    // button — the plain starting phase renders no line at all.
    const { store } = seedStore("starting")
    store.messagesByTab.harness.push({
      id: "c1",
      role: "compact",
      round: 1,
      summary: "",
      status: "running",
      messagesCompacted: 0,
    })
    const wrapper = mountRow(store)
    await nextTick()
    expect(wrapper.find('[data-testid="branch-waiting-phase"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="stop-waiting"]').exists()).toBe(false)
    expect(wrapper.text()).not.toContain("Waiting for compaction")
  })

  it("keeps a pending stopping label when a compaction starts", async () => {
    // The live compaction probe is gone: a running compact bubble no
    // longer switches a pending "stopping" phase into a compaction wait.
    const { store } = seedStore("stopping")
    const wrapper = mountRow(store)
    await nextTick()
    expect(wrapper.find('[data-testid="branch-waiting-phase"]').text()).toContain(
      "Stopping the current reply",
    )

    store.messagesByTab.harness.push({
      id: "c1",
      role: "compact",
      round: 1,
      summary: "",
      status: "running",
      messagesCompacted: 0,
    })
    await nextTick()

    expect(wrapper.find('[data-testid="branch-waiting-phase"]').text()).toContain(
      "Stopping the current reply",
    )
    expect(wrapper.find('[data-testid="stop-waiting"]').exists()).toBe(false)
    expect(wrapper.text()).not.toContain("Waiting for compaction")
  })

  it("renders no phase line when the operation is in its plain starting phase", async () => {
    const { store } = seedStore("starting")
    const wrapper = mountRow(store)
    await nextTick()
    expect(wrapper.find('[data-testid="branch-waiting-phase"]').exists()).toBe(false)
  })

  it("shows the waiting line only on the user row that owns the operation", async () => {
    const { store, message, second } = seedStore("stopping", 1)
    const first = mount(ChatMessage, {
      props: { message, messageIdx: 0, tabId: "harness" },
      global: { plugins: [pinia], stubs: STUBS },
    })
    const other = mount(ChatMessage, {
      props: { message: second, messageIdx: 1, tabId: "harness" },
      global: { plugins: [pinia], stubs: STUBS },
    })
    await nextTick()
    expect(first.find('[data-testid="branch-waiting-phase"]').exists()).toBe(true)
    expect(other.find('[data-testid="branch-waiting-phase"]').exists()).toBe(false)
    expect(other.find('[data-testid="stop-waiting"]').exists()).toBe(false)
    first.unmount()
    other.unmount()
  })

  it("regenerate shows the line on its turn's user row, not the last one", async () => {
    const { store, message, second } = seedStore("stopping", 1)
    const target = mount(ChatMessage, {
      props: { message, messageIdx: 0, tabId: "harness" },
      global: { plugins: [pinia], stubs: STUBS },
    })
    const other = mount(ChatMessage, {
      props: { message: second, messageIdx: 1, tabId: "harness" },
      global: { plugins: [pinia], stubs: STUBS },
    })
    await nextTick()
    expect(target.find('[data-testid="branch-waiting-phase"]').text()).toContain(
      "Stopping the current reply",
    )
    expect(other.find('[data-testid="branch-waiting-phase"]').exists()).toBe(false)
    target.unmount()
    other.unmount()
  })

  it("falls back to the last user row when the operation has no turnIndex", async () => {
    const { store, message, second } = seedStore("stopping", null)
    const first = mount(ChatMessage, {
      props: { message, messageIdx: 0, tabId: "harness" },
      global: { plugins: [pinia], stubs: STUBS },
    })
    const other = mount(ChatMessage, {
      props: { message: second, messageIdx: 1, tabId: "harness" },
      global: { plugins: [pinia], stubs: STUBS },
    })
    await nextTick()
    expect(first.find('[data-testid="branch-waiting-phase"]').exists()).toBe(false)
    expect(other.find('[data-testid="branch-waiting-phase"]').exists()).toBe(true)
    first.unmount()
    other.unmount()
  })
})
