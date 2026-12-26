/**
 * Two conversations beside each other in the Chat tab: offered from 1100 px on,
 * each with its own transcript, draft, attachments and stop key.
 */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h, inject, nextTick, ref } from "vue"

import ChatTab from "./ChatTab.vue"
import ChatMessage from "@/features/chat/message/ChatMessage.vue"
import { provideSessionCanvas } from "@/features/session/model/canvas/sessionCanvas"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { useChatStore } from "@/features/chat/store/chat"
import { _resetUIPrefsForTests } from "@/platform/prefs/uiPrefs"

const INSTANCE = {
  id: "g1",
  graph_id: "g1",
  type: "terrarium",
  creatures: [{ name: "alice" }, { name: "bob" }, { name: "carol" }],
  channels: [{ name: "team" }],
}
const RAIL = 176
const SIDE_SHARE = 0.42

class FakeSocket {
  static OPEN = 1
  readyState = 1
  sent = []
  send(text) {
    this.sent.push(JSON.parse(text))
  }
  close() {}
}

let wrapper, chat, session, observers, windowWidth
const at = (test) => wrapper.find(`[data-test="${test}"]`)
const settle = async () => {
  await flushPromises()
  observers.forEach((o) => o.callback())
  await flushPromises()
  await vi.dynamicImportSettled()
  await flushPromises()
}

async function resize(width) {
  windowWidth = width
  window.innerWidth = width
  window.dispatchEvent(new Event("resize"))
  await settle()
}

async function show(width = 1280) {
  windowWidth = width
  window.innerWidth = width
  setActivePinia(createPinia())
  chat = useChatStore()
  chat.initForInstance(INSTANCE)
  chat.openTab(chat.activeTab)
  chat._historyLoaded = true
  const Host = defineComponent({
    setup() {
      session = provideSessionV2(
        createSessionV2({ instance: ref(INSTANCE), instanceId: ref("g1"), chat }),
      )
      provideSessionCanvas(session, { phone: ref(false) })
      return () => h(ChatTab)
    },
  })
  wrapper = mount(Host, {
    attachTo: document.body,
    global: {
      provide: { chatStore: chat },
      stubs: {
        Dock: { template: "<div />" },
        SideView: { template: "<aside data-test='side' />" },
        ComposerModelPicker: {
          props: ["tabKey"],
          template: "<i data-test='model'>{{ tabKey }}</i>",
        },
        ActionButtons: { template: "<i />" },
      },
    },
  })
  await settle()
}

beforeEach(() => {
  localStorage.clear()
  _resetUIPrefsForTests()
  observers = []
  vi.stubGlobal("WebSocket", FakeSocket)
  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(callback) {
        this.callback = callback
        observers.push(this)
      }
      observe() {}
      disconnect() {}
    },
  )
  // The app's own rail takes 240 px; the side view its share of what is left.
  vi.spyOn(HTMLElement.prototype, "offsetWidth", "get").mockImplementation(function () {
    const tab = windowWidth - 240
    if (this.dataset.test === "conversation-rail") return RAIL
    if (this.dataset.test === "v2-columns") {
      const side = wrapper?.find("[data-test='side']").exists() ? tab * SIDE_SHARE : 0
      return tab - RAIL - side
    }
    return tab
  })
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe("two conversations in the Chat tab", () => {
  it("opens beside the first from the rail, takes its own messages, and closes with one click", async () => {
    await show()
    expect(at("v2-second-column").exists()).toBe(false)
    expect(at("beside-alice").exists()).toBe(false)
    await at("beside-bob").trigger("click")
    await settle()
    const second = at("v2-second-column")
    expect(second.text()).toContain("bob")
    expect(chat.activeTab).toBe("alice")
    expect(wrapper.findAll("[data-test='model']").map((m) => m.text())).toEqual(["alice", "bob"])

    chat._ws = new FakeSocket()
    const [first, own] = wrapper.findAll("textarea")
    await first.setValue("draft for alice")
    await own.setValue("hello bob")
    await own.trigger("keydown", { key: "Enter" })
    await flushPromises()
    expect(chat._ws.sent.map((m) => [m.target, m.content[0].text])).toEqual([["bob", "hello bob"]])
    expect(own.element.value).toBe("")
    expect(first.element.value).toBe("draft for alice")
    expect(second.text()).toContain("hello bob")

    // A third choice replaces the second column.
    await at("switch-carol").trigger("click", { ctrlKey: true })
    await settle()
    expect(wrapper.findAll("textarea")).toHaveLength(2)
    expect([chat.activeTab, chat.secondTab]).toEqual(["alice", "carol"])

    await at("v2-second-close").trigger("click")
    await settle()
    expect(at("v2-second-column").exists()).toBe(false)
    expect(wrapper.findAll("textarea")).toHaveLength(1)
  })

  it("picking the second one in the rail lets the two change places, drafts and attachments too", async () => {
    await show()
    await at("beside-bob").trigger("click")
    await settle()
    const [first, own] = wrapper.findAll("textarea")
    await first.setValue("for alice")
    await own.setValue("for bob")
    const file = { id: "f", name: "plan.md", kind: "file" }
    session.secondColumn.attachments.value = [file]
    await at("switch-bob").trigger("click")
    await settle()
    expect([chat.activeTab, chat.secondTab]).toEqual(["bob", "alice"])
    expect(wrapper.findAll("textarea").map((b) => b.element.value)).toEqual([
      "for bob",
      "for alice",
    ])
    expect(session.column.attachments.value).toEqual([file])
    expect(session.secondColumn.attachments.value).toEqual([])
  })

  it("Esc stops the conversation that was used last", async () => {
    await show()
    await at("beside-bob").trigger("click")
    await settle()
    chat.processingByTab = { alice: true, bob: true }
    const interrupt = vi.spyOn(chat, "interrupt").mockResolvedValue()
    const esc = () => window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }))
    await nextTick()
    esc()
    expect(interrupt.mock.calls).toEqual([["alice"]])
    await at("v2-second-column").trigger("pointerdown")
    esc()
    expect(interrupt.mock.calls).toEqual([["alice"], ["bob"]])
    await wrapper.findAll("textarea")[0].trigger("focusin")
    esc()
    expect(interrupt.mock.calls.at(-1)).toEqual(["alice"])
  })

  it("is not offered below 1100 px; a remembered one comes back with the room", async () => {
    await show(1099)
    expect(at("beside-bob").exists()).toBe(false)
    await at("switch-bob").trigger("click", { ctrlKey: true })
    await settle()
    expect(at("v2-second-column").exists()).toBe(false)
    expect(chat.activeTab).toBe("bob")

    await resize(1100)
    await at("beside-alice").trigger("click")
    await settle()
    expect(at("v2-second-column").exists()).toBe(true)
    expect(chat.visibleTabs).toEqual(["bob", "alice"])
    await resize(1000)
    expect(at("v2-second-column").exists()).toBe(false)
    expect(chat.visibleTabs).toEqual(["bob"])

    wrapper.unmount()
    await show(1280)
    expect(chat.activeTab).toBe("bob")
    expect(at("v2-second-column").text()).toContain("alice")
  })

  it("never shows a remembered conversation the session no longer has", async () => {
    localStorage.setItem(
      "chat-tabs-g1",
      JSON.stringify({ tabs: ["alice", "gone"], activeTab: "alice", secondTab: "gone" }),
    )
    await show()
    expect(at("v2-second-column").exists()).toBe(false)
  })

  it("a sub-agent's call in the second column is looked up under that conversation", async () => {
    await show()
    wrapper.unmount()
    const parents = []
    const Probe = { setup: () => () => (parents.push(inject("messageTab").value), h("i")) }
    wrapper = mount(ChatMessage, {
      props: {
        message: { id: "m", role: "assistant", parts: [{ type: "tool", id: "t", name: "x" }] },
        messageIdx: 0,
        tabId: "bob",
      },
      global: {
        provide: { chatStore: chat },
        stubs: { ToolCallBlock: Probe, ToolCallBatch: Probe },
      },
    })
    expect(parents).toEqual(["bob"])
  })

  it("steps aside for a side view it leaves no room for; the conversation in use stays", async () => {
    await show(1280)
    await at("beside-bob").trigger("click")
    await settle()
    session.openSide("file", { path: "a.py" })
    await settle()
    expect(at("v2-second-column").exists()).toBe(false)
    expect(chat.activeTab).toBe("alice")
    session.closeSide()
    await settle()
    expect(at("v2-second-column").text()).toContain("bob")

    await at("v2-second-column").trigger("pointerdown")
    session.openSide("file", { path: "b.py" })
    await settle()
    expect(at("v2-second-column").exists()).toBe(false)
    expect(chat.activeTab).toBe("bob")
    // Opening one from the rail takes the place of the side view.
    await at("beside-carol").trigger("click")
    await settle()
    expect(at("side").exists()).toBe(false)
    expect(at("v2-second-column").text()).toContain("carol")

    // So it does with a pinned window below that side view.
    session.pinWidget("usage")
    session.openSide("file", { path: "c.py" })
    await settle()
    expect(at("v2-second-column").exists()).toBe(false)
    await at("beside-alice").trigger("click")
    await settle()
    expect(at("side").exists()).toBe(false)
    expect(at("v2-second-column").text()).toContain("alice")
    wrapper.unmount()

    await show(1920)
    session.openSide("file", { path: "a.py" })
    await settle()
    expect(at("side").exists()).toBe(true)
    expect(at("v2-second-column").exists()).toBe(true)
  })

  it("a channel's member list gives way where three columns do not fit", async () => {
    await show(1280)
    await at("switch-ch:team").trigger("click")
    await settle()
    expect(at("channel-members").exists()).toBe(true)
    await at("beside-bob").trigger("click")
    await settle()
    expect(at("channel-members").exists()).toBe(false)
    expect(at("channel-members-show").exists()).toBe(false)
    await resize(1920)
    expect(at("channel-members").exists()).toBe(true)
    expect(at("v2-second-column").exists()).toBe(true)
  })
})
