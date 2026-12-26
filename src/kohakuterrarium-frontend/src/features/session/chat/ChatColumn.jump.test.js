import { createPinia, setActivePinia } from "pinia"
import { flushPromises, shallowMount } from "@vue/test-utils"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { reactive, ref, shallowRef } from "vue"

const state = vi.hoisted(() => ({ ctx: null, composer: null, viewport: null }))
vi.mock("@/features/session/model/sessionContext", () => ({ useSessionV2: () => state.ctx }))
vi.mock("@/features/session/chat/composer/useComposerSend", () => ({
  useComposerSend: () => state.composer,
}))
vi.mock("@/features/chat/transcript/useTranscriptViewport", () => ({
  useTranscriptViewport: () => state.viewport,
}))
vi.mock("@/platform/i18n/sessionTexts", () => ({ useV2T: () => (key) => key }))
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
    sessionId: ref("session"),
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
    tailSignature: ref("0"),
    processing: ref(false),
    isNearBottom: ref(nearBottom),
    seesEnd: ref(false),
    atEnd: ref(true),
    handlers: {},
    detach: vi.fn(),
    followAfterSend: vi.fn(),
  }
  wrapper = shallowMount(ChatColumn, {
    slots,
    global: {
      stubs: {
        ChatTranscript: false,
        ChatTranscriptSection: false,
        SteadyText: false,
        JumpToLatest: false,
        Teleport: false,
        Transition: true,
      },
    },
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

  it("says it reconnects, except while the notice above names a missing machine", async () => {
    show()
    const says = () => wrapper.find(".kt-transcript-reconnect").exists()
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
    const retry = () => wrapper.find("[data-history-retry]").exists()
    const earlier = () => wrapper.find(".kt-transcript-earlier").exists()
    await flushPromises()
    expect(retry()).toBe(true)
    state.composer.gone.value = true
    await flushPromises()
    expect([retry(), earlier()]).toEqual([false, false])
    // Those that the page holds already can still be shown.
    state.viewport.windowStart.value = 5
    await flushPromises()
    expect(earlier()).toBe(true)
  })

  it("sends a phone to the answer below only while the machine can take it", async () => {
    const approval = {
      id: 1,
      role: "ui_event",
      interactive: true,
      uiEventType: "confirm",
      payload: { tool: "write", args: [], options: [{ id: "allow_once" }, { id: "deny" }] },
    }
    const second = { ...approval, id: 2 }
    show({ messages: [approval, second], slots: { above: "<p />" } })
    state.ctx.chat.awayName = ""
    state.ctx.chat.machineAwayAt = () => state.ctx.chat.awayName
    state.ctx.chat.viewsRunningBranch = () => true
    state.viewport.processing.value = true
    const drawn = () =>
      ["WaitsBelow", "ChatMessage"].map((name) => wrapper.findAllComponents({ name }).length)
    await flushPromises()
    expect(drawn()).toEqual([1, 0])
    expect(wrapper.findComponent({ name: "WaitsBelow" }).props("count")).toBe(2)
    state.ctx.chat.awayName = "desk"
    await flushPromises()
    expect(drawn()).toEqual([0, 2])
    expect(wrapper.text()).not.toContain("chat.processingAsk")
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
    const label = () => wrapper.get(".kt-transcript-processing__label").text()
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
