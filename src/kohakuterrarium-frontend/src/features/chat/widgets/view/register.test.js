import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { nextTick, ref } from "vue"

vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({ t: (key, params) => (params ? `${key}:${JSON.stringify(params)}` : key) }),
  translate: (locale, key) => key,
}))

import { registerViewWidgetRenderer } from "./register.js"
import { onViewWidgetAck, resetViewController } from "./viewController.js"
import { registerView, resetViews } from "./views.js"
import WidgetBlock from "@/features/chat/widgets/WidgetBlock.vue"
import { widgetFromMessage } from "@/features/chat/widgets/widgetModel.js"
import { _replayEvents, useChatStore } from "@/features/chat/store/chat"
import { findWidgetRenderer, helloRenderers, unregisterWidgetRenderer } from "@/ext/kinds/widgets"

function chat(scope = "alice") {
  const store = useChatStore(scope)
  store.messagesByTab = { alice: [] }
  store.tabs = ["alice"]
  store.activeTab = "alice"
  const sent = []
  store._ws = { readyState: WebSocket.OPEN, send: (raw) => sent.push(JSON.parse(raw)) }
  return { store, sent }
}

function traceLike(owner = "alice") {
  const on = ref(false)
  const revision = ref(0)
  return registerView({
    id: `session.trace:${owner}`,
    kind: "session.trace",
    owner,
    title: "Trace",
    state: () => ({ errors_only: on.value }),
    revision: () => revision.value,
    actions: {
      set_errors_only: {
        title: "Errors only",
        args: { value: "boolean" },
        describe: ({ value }) => ({ from: String(on.value), to: String(value) }),
        apply: ({ value }) => {
          on.value = value
          revision.value++
          return null
        },
      },
    },
  })
}

function frame(id, spec) {
  return {
    type: "widget",
    source: "alice",
    event_id: id,
    surface: "chat",
    interactive: true,
    payload: {
      renderer: "kt.view",
      version: 1,
      title: "",
      spec,
      state: {},
      fallback: "",
      routing: "drop",
    },
  }
}

function expectNothing(wrapper) {
  expect(wrapper.find("*").exists()).toBe(false)
  expect(wrapper.text()).toBe("")
}

const widgetMsgs = (sent) => sent.filter((f) => f.type === "widget_msg")

function draw(store, id) {
  const message = store.messagesByTab.alice.find((m) => m.eventId === id)
  return mount(WidgetBlock, {
    props: { widget: widgetFromMessage(message), host: { send: vi.fn() } },
  })
}

describe("kt.view renderer", () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    resetViews()
    resetViewController()
    unregisterWidgetRenderer("kt.view")
    registerViewWidgetRenderer()
  })
  afterEach(() => {
    unregisterWidgetRenderer("kt.view")
    resetViews()
    resetViewController()
  })

  it("is announced as kt.view version 1 and registers once", () => {
    expect(helloRenderers()["kt.view"]).toBe(1)
    const entry = findWidgetRenderer("kt.view")
    registerViewWidgetRenderer()
    expect(findWidgetRenderer("kt.view")).toBe(entry)
    expect(entry.surfaces).toEqual(["chat"])
    expect(entry.hidden({ id: "w_any", renderer: "kt.view", spec: { op: "propose" } })).toBe(true)
    expect(entry.onAck).toBe(onViewWidgetAck)
    expect(entry.summary).toBe(null)
    expect(entry.icon).toBe(null)
  })

  it("a widget for inputs another window sent: no reply, nothing drawn", async () => {
    traceLike()
    const { store, sent } = chat()
    store._onMessage(frame("w_l", { op: "list", inputs: ["c_elsewhere"] }))
    store._onMessage(
      frame("w_p", {
        op: "propose",
        inputs: ["c_elsewhere"],
        view: "session.trace:alice",
        action: "set_errors_only",
        args: { value: true },
        revision: 0,
      }),
    )
    expect(widgetMsgs(sent)).toEqual([])
    expectNothing(draw(store, "w_l"))
    expectNothing(draw(store, "w_p"))
  })

  it("owned listings and proposals reply but draw nothing in the owning window either", async () => {
    traceLike()
    traceLike("bob")
    const { store, sent } = chat()
    await store.send("show only errors")
    const input = sent.find((f) => f.type === "input").event_id
    store._onMessage(frame("w_l", { op: "list", inputs: [input] }))
    store._onMessage(frame("w_l", { op: "list", inputs: [input] }))
    const listing = widgetMsgs(sent)
    expect(listing).toHaveLength(1)
    expect(listing[0]).toMatchObject({ target: "alice", event_id: "w_l", name: "views" })
    expect(listing[0].data.views.map((v) => v.id)).toEqual(["session.trace:alice"])
    expectNothing(draw(store, "w_l"))

    store._onMessage(
      frame("w_p", {
        op: "propose",
        inputs: [input],
        view: "session.trace:alice",
        action: "set_errors_only",
        args: { value: true },
        revision: 0,
      }),
    )
    expect(widgetMsgs(sent)).toHaveLength(1)
    expectNothing(draw(store, "w_p"))

    store._onMessage(
      frame("w_u", {
        op: "propose",
        inputs: [input],
        view: "session.trace:nobody",
        action: "set_errors_only",
        args: { value: true },
        revision: 0,
      }),
    )
    expect(widgetMsgs(sent).at(-1)).toMatchObject({
      event_id: "w_u",
      name: "result",
      data: { outcome: "unavailable" },
    })
    expectNothing(draw(store, "w_u"))
  })

  it("the server closing a pending proposal withdraws it without a reply", async () => {
    const view = traceLike()
    const { store, sent } = chat()
    await store.send("errors please")
    const input = sent.find((f) => f.type === "input").event_id
    store._onMessage(
      frame("w_p", {
        op: "propose",
        inputs: [input],
        view: "session.trace:alice",
        action: "set_errors_only",
        args: { value: true },
        revision: 0,
      }),
    )
    expect(view.entry.proposal).not.toBe(null)
    store._onMessage({
      type: "widget_close",
      source: "alice",
      event_id: "w_p",
      payload: { reason: "timeout" },
    })
    await nextTick()
    expect(view.entry.proposal).toBe(null)
    expect(widgetMsgs(sent)).toEqual([])
  })

  it("history replay of a recorded kt.view widget calls no hook and draws nothing", () => {
    traceLike()
    const { store, sent } = chat()
    const { messages } = _replayEvents(
      [],
      [
        {
          type: "widget",
          widget_id: "w_old",
          renderer: "kt.view",
          spec: {
            op: "propose",
            inputs: ["c_x"],
            view: "session.trace:alice",
            action: "set_errors_only",
            args: { value: true },
            revision: 0,
          },
        },
        { type: "widget_close", widget_id: "w_old" },
      ],
      null,
      "alice",
    )
    store.messagesByTab.alice = messages
    expect(widgetMsgs(sent)).toEqual([])
    expectNothing(draw(store, "w_old"))
  })
})
