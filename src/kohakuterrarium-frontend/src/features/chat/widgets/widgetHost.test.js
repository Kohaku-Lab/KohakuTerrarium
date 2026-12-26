import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { reactive } from "vue"
import { beforeEach, describe, expect, it, vi } from "vitest"

import CanvasWidgetView from "./CanvasWidgetView.vue"
import { makeWidgetHost } from "./widgetHost.js"
import { widgetFromMessage } from "@/state/message/widgetModel.js"
import { useCanvasStore } from "@/features/canvas/store/canvas"

function chatStore(messages) {
  return reactive({
    messagesByTab: { agent: messages },
    submitWidgetMessage: vi.fn(),
    setWidgetState: vi.fn(),
  })
}

const appMessage = (extra = {}) => ({
  id: "ui_w_1",
  role: "widget",
  eventId: "w_1",
  renderer: "kt.app",
  title: "Planner",
  spec: { html: "<p>x</p>" },
  state: {},
  surface: "chat",
  ...extra,
})

beforeEach(() => setActivePinia(createPinia()))

describe("widget host", () => {
  it("routes messages and state to the creature tab, with live theme tokens", () => {
    const store = chatStore([appMessage()])
    const host = makeWidgetHost({ store, tab: () => "agent", eventId: "w_1" })
    host.send("done", { a: 1 })
    host.setState({ tab: 2 })
    expect(store.submitWidgetMessage).toHaveBeenCalledWith(
      "agent",
      "w_1",
      "done",
      { a: 1 },
      "renderer",
    )
    host.send("picked", { b: 2 }, "app")
    expect(store.submitWidgetMessage).toHaveBeenLastCalledWith(
      "agent",
      "w_1",
      "picked",
      { b: 2 },
      "app",
    )
    expect(store.setWidgetState).toHaveBeenCalledWith("agent", "w_1", { tab: 2 })
    expect(host.awayAt).toBe("")
    store.machineAwayAt = (tab) => (tab === "agent" ? "desk" : "")
    expect(host.awayAt).toBe("desk")
    expect(host.theme.vars["--kt-bg"]).toBeTruthy()
    expect(["light", "dark"]).toContain(host.theme.scheme)
  })

  it("openInCanvas moves a chat widget onto the canvas of the same scope", () => {
    const message = appMessage()
    const store = chatStore([message])
    const canvas = useCanvasStore("scope-a")
    makeWidgetHost({ store, tab: "agent", eventId: "w_1", canvas }).openInCanvas()
    expect(message.surfaceOverride).toBe("canvas")
    expect(widgetFromMessage(message).surface).toBe("canvas")
    expect(canvas.artifacts.map((a) => [a.type, a.content])).toEqual([["widget", "w_1"]])
  })
})

describe("CanvasWidgetView", () => {
  it("draws the widget as long as it is in the conversation", async () => {
    const store = chatStore([appMessage()])
    const view = mount(CanvasWidgetView, { props: { store, eventId: "w_1" } })
    const drawn = () => view.find('[data-test="app-frame"]').exists()
    expect(drawn()).toBe(true)
    store.messagesByTab.agent = []
    await view.vm.$nextTick()
    expect([drawn(), view.text() !== ""]).toEqual([false, true])
  })
})
