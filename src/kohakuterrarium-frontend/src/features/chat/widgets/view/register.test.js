import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { ref } from "vue"

import { registerViewWidgetRenderer } from "./register.js"
import { resetViewController } from "./viewController.js"
import { registerView, resetViews, windowSaid } from "./views.js"
import WidgetBlock from "@/features/chat/widgets/WidgetBlock.vue"
import { widgetFromMessage } from "@/state/message/widgetModel.js"
import { _replayEvents, useChatStore } from "@/features/chat/store/chat"
import { unregisterWidgetRenderer } from "@/ext/kinds/chat/widgets"

function chat() {
  const store = useChatStore("alice")
  store.messagesByTab = { alice: [] }
  store.tabs = ["alice"]
  store.activeTab = "alice"
  const sent = []
  store._ws = { readyState: WebSocket.OPEN, send: (raw) => sent.push(JSON.parse(raw)) }
  return { store, sent }
}

function drawn(message) {
  return mount(WidgetBlock, {
    props: { widget: widgetFromMessage(message), host: { send: vi.fn() } },
  })
}

describe("kt.view in the chat of a window", () => {
  const tab = ref("chat")

  beforeEach(() => {
    vi.useFakeTimers()
    setActivePinia(createPinia())
    unregisterWidgetRenderer("kt.view")
    registerViewWidgetRenderer()
    tab.value = "chat"
    registerView({
      id: "page:alice",
      owner: "alice",
      settings: () => ({
        tab: {
          values: ["chat", "graph"],
          now: tab.value,
          set: (value) => (tab.value = value),
          said: () => ({ key: "viewChange.open" }),
        },
      }),
      mark: () => tab.value,
      keep: () => () => (tab.value = "chat"),
    })
  })
  afterEach(() => {
    unregisterWidgetRenderer("kt.view")
    resetViewController()
    resetViews()
    vi.useRealTimers()
  })

  it("is acted on and answered once, and the chat draws nothing for it", async () => {
    const { store, sent } = chat()
    const { page, message } = windowSaid("alice")
    const spec = { page, message, op: "set", change: "tab", to: "graph" }
    const frame = {
      type: "widget",
      source: "alice",
      event_id: "w_1",
      surface: "chat",
      interactive: true,
      payload: { renderer: "kt.view", version: 2, spec, state: {}, routing: "drop" },
    }
    store._onMessage(frame)
    store._onMessage(frame)
    await vi.advanceTimersByTimeAsync(50)
    const answers = sent.filter((f) => f.type === "widget_msg")
    expect(answers).toMatchObject([
      { target: "alice", event_id: "w_1", name: "view", data: { outcome: "changed" } },
    ])
    expect(tab.value).toBe("graph")
    const row = store.messagesByTab.alice.find((m) => m.eventId === "w_1")
    expect(drawn(row).find("*").exists()).toBe(false)
  })

  it("in the record of a session it changes nothing and draws nothing", async () => {
    const { page, message } = windowSaid("alice")
    const spec = { page, message, op: "set", change: "tab", to: "graph" }
    const { messages } = _replayEvents(
      [],
      [{ type: "widget", widget_id: "w_old", renderer: "kt.view", spec }],
      null,
      "alice",
    )
    await vi.advanceTimersByTimeAsync(50)
    expect(tab.value).toBe("chat")
    expect(messages).toHaveLength(1)
    expect(drawn(messages[0]).find("*").exists()).toBe(false)
  })
})
