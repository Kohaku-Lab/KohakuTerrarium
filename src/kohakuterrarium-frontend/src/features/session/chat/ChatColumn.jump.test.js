import { createPinia, setActivePinia } from "pinia"
import { flushPromises, shallowMount } from "@vue/test-utils"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { reactive, ref, shallowRef } from "vue"

const state = vi.hoisted(() => ({ ctx: null, composer: null, viewport: null }))
vi.mock("@/features/session/model/sessionContext", () => ({ useSessionV2: () => state.ctx }))
vi.mock("@/features/session/chat/useComposerSend", () => ({
  useComposerSend: () => state.composer,
}))
vi.mock("@/features/session/chat/useTranscriptViewport", () => ({
  useTranscriptViewport: () => state.viewport,
}))
vi.mock("@/features/session/model/v2Strings", () => ({ useV2T: () => (key) => key }))
vi.mock("@/platform/i18n/i18n", () => ({ useI18n: () => ({ t: (key) => key }) }))

import ChatColumn from "./ChatColumn.vue"

let wrapper
const button = () => {
  const el = state.viewport.viewportEl.value.querySelector('[data-test="jump-to-latest"]')
  return { exists: () => !!el, trigger: (name) => el.dispatchEvent(new Event(name)) }
}

function show({ nearBottom = false, messages = [{ id: 1 }], page = null, slots = {} } = {}) {
  state.composer = {
    inputText: ref(""),
    composerEl: ref(null),
    sideConversation: {},
    gone: ref(false),
  }
  state.ctx = {
    chat: reactive({
      activeTab: "alice",
      _instanceId: "session",
      _historyLoaded: true,
      tokenUsage: {},
      historyPageByTab: { alice: page },
      ensureVisibleHistory: vi.fn(),
      refreshHistoryHead: vi.fn(async () => ({ applied: true })),
      runningJobCountForTab: () => 0,
    }),
    instance: ref({ id: "session" }),
    focused: ref(true),
    column: { actions: shallowRef(null), attachments: ref([]), scrollPositions: new Map() },
  }
  state.viewport = {
    viewportEl: ref(document.createElement("div")),
    messages: ref(messages),
    windowMessages: ref(messages),
    windowStart: ref(0),
    hasOlderHistory: ref(false),
    earlierState: ref("start"),
    processing: ref(false),
    isNearBottom: ref(nearBottom),
    handlers: {},
    detach: vi.fn(),
    followAfterSend: vi.fn(),
  }
  wrapper = shallowMount(ChatColumn, {
    slots,
    global: { stubs: { JumpToLatest: false, Teleport: false, Transition: true } },
  })
}

beforeEach(() => {
  setActivePinia(createPinia())
  wrapper = null
})
afterEach(() => wrapper?.unmount())

describe("ChatColumn jump to latest", () => {
  it("shows only while the reader is above the newest message", async () => {
    show({ nearBottom: true })
    expect(button().exists()).toBe(false)
    state.viewport.isNearBottom.value = false
    await wrapper.vm.$nextTick()
    expect(button().exists()).toBe(true)
  })

  it("lies in the scrolling element, so a swipe that starts on it scrolls", () => {
    show()
    expect(button().exists()).toBe(true)
    expect(wrapper.element.querySelector('[data-test="jump-to-latest"]')).toBeNull()
  })

  it("says it reconnects, except while the notice above names a missing machine", async () => {
    show()
    const says = () =>
      wrapper.findComponent({ name: "ChatTranscriptSection" }).props("reconnecting")
    state.ctx.chat.wsStatus = "reconnecting"
    await flushPromises()
    expect(says()).toBe(true)
    state.ctx.chat.machineMissing = true
    await flushPromises()
    expect(says()).toBe(false)
  })

  it("offers no retry for the messages of a creature that left the session", async () => {
    show()
    state.viewport.earlierState.value = "failed"
    state.viewport.hasOlderHistory.value = true
    const top = () => wrapper.findComponent({ name: "ChatTranscriptSection" }).props()
    await flushPromises()
    expect(top()).toMatchObject({ earlierState: "failed", canLoadEarlier: true })
    state.composer.gone.value = true
    await flushPromises()
    expect(top()).toMatchObject({ earlierState: "gone", earlierStatus: "", canLoadEarlier: false })
    // Those that the page holds already can still be shown.
    state.viewport.windowStart.value = 5
    await flushPromises()
    expect(top().canLoadEarlier).toBe(true)
  })

  it("does not greet in the empty chat of a creature that left", async () => {
    show({ messages: [] })
    state.viewport.earlierState.value = "failed"
    state.composer.gone.value = true
    await flushPromises()
    expect(wrapper.findComponent({ name: "ChatEmptyHero" }).exists()).toBe(false)
  })

  it("sends a phone to the answer below only while the machine can take it", async () => {
    const approval = {
      id: 1,
      role: "ui_event",
      interactive: true,
      uiEventType: "confirm",
      payload: { tool: "write", args: [], options: [{ id: "allow_once" }, { id: "deny" }] },
    }
    show({ messages: [approval], slots: { above: "<p />" } })
    state.ctx.chat.awayName = ""
    state.ctx.chat.machineAwayAt = () => state.ctx.chat.awayName
    state.ctx.chat.viewsRunningBranch = () => true
    state.viewport.processing.value = true
    const section = () => wrapper.findComponent({ name: "ChatTranscriptSection" })
    const drawn = () => section().props("renderMessage")(approval, {}).type.__name
    await flushPromises()
    expect(drawn()).toBe("WaitsBelow")
    state.ctx.chat.awayName = "desk"
    await flushPromises()
    expect(drawn()).toBe("ChatMessage")
    expect(section().props("processingLabel")).not.toBe("chat.processingAsk")
  })

  it("says that a question waits for the user, not that the creature writes", async () => {
    const approval = {
      id: 1,
      role: "ui_event",
      interactive: true,
      uiEventType: "confirm",
      payload: { tool: "write", args: [], options: [{ id: "allow_once" }, { id: "deny" }] },
    }
    show({ messages: [approval] })
    state.ctx.chat.viewsRunningBranch = () => true
    state.viewport.processing.value = true
    await flushPromises()
    const label = () =>
      wrapper.findComponent({ name: "ChatTranscriptSection" }).props("processingLabel")
    expect(label()).toBe("chat.processingAsk")
    const asks = (uiEventType) => ({ ...approval, uiEventType, payload: {} })
    state.viewport.messages.value = [asks("ask_text")]
    await flushPromises()
    expect(label()).toBe("chat.processingAsk")
    // A card with buttons does not hold the turn.
    state.viewport.messages.value = [asks("card")]
    await flushPromises()
    expect(label()).toBe("chat.processingStreaming")
    state.viewport.messages.value = [{ ...approval, superseded: true }]
    await flushPromises()
    expect(label()).toBe("chat.processingStreaming")
  })

  it("is absent in an empty conversation", () => {
    show({ messages: [] })
    expect(button().exists()).toBe(false)
  })

  it("goes to the tail and follows it", async () => {
    show()
    await button().trigger("click")
    await flushPromises()
    expect(state.viewport.followAfterSend).toHaveBeenCalledOnce()
    expect(state.ctx.chat.refreshHistoryHead).not.toHaveBeenCalled()
  })

  it("loads the newest page first when the shown history ends before it", async () => {
    show({ page: { hasNewer: true } })
    const order = []
    state.ctx.chat.refreshHistoryHead.mockImplementation(async () => order.push("load"))
    state.viewport.followAfterSend.mockImplementation(() => order.push("scroll"))
    await button().trigger("click")
    await flushPromises()
    expect(order).toEqual(["load", "scroll"])
  })
})
