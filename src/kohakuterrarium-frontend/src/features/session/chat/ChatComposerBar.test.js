import { flushPromises, mount, shallowMount } from "@vue/test-utils"
import { afterEach, describe, expect, it, vi } from "vitest"
import { nextTick, reactive, ref } from "vue"

const density = vi.hoisted(() => ({ compact: false, finger: false }))
vi.mock("@/platform/device/useDensity", async () => {
  const { ref } = await import("vue")
  return { useDensity: () => ({ isCompact: ref(density.compact), byFinger: ref(density.finger) }) }
})
vi.mock("@/platform/i18n/locale", async (importOriginal) => ({
  ...(await importOriginal()),
  useLocaleStore: () => ({ locale: "en" }),
}))

import ChatComposerBar from "./ChatComposerBar.vue"

function makeComposer() {
  return {
    slash: {
      open: ref(false),
      loading: ref(false),
      error: ref(null),
      entries: ref([]),
      selectedIndex: ref(0),
      activeDescendant: ref(null),
      reopen: vi.fn(),
    },
    inputText: ref(""),
    attachments: ref([]),
    composerEl: ref(null),
    processing: ref(true),
    placeholder: ref(""),
    labels: ref({}),
    onInputChanged: vi.fn(),
  }
}

describe("ChatComposerBar", () => {
  it("sends a queued message now by interrupting its tab's turn", async () => {
    const chat = reactive({
      machineAwayAt: () => "",
      queuedMessagesByTab: { alice: [{ id: "u_1", eventId: "c_1", content: "hi" }] },
      messagesByTab: {},
      interrupt: vi.fn(),
      cancelQueuedMessage: vi.fn(),
    })
    const wrapper = shallowMount(ChatComposerBar, {
      props: { composer: makeComposer(), chat, tabKey: "alice" },
    })

    await wrapper.find("button[title='Send now (stops the current reply)']").trigger("click")

    expect(chat.interrupt).toHaveBeenCalledWith("alice", { sendNow: true })
    expect(chat.cancelQueuedMessage).not.toHaveBeenCalled()
    expect(
      wrapper.find("button[title='Send now (stops the current reply)']").attributes("aria-label"),
    ).toBe("Send now (stops the current reply)")
    wrapper.unmount()
  })

  it("sends a message that a restart left unsent, or takes it back", async () => {
    const row = { id: "u_1", eventId: "c_1", content: "hi", unsent: true, locked: true }
    const chat = reactive({
      machineAwayAt: () => "",
      queuedMessagesByTab: { alice: [row] },
      messagesByTab: {},
      interrupt: vi.fn(),
      sendUnsentMessage: vi.fn(),
      cancelQueuedMessage: vi.fn(async () => true),
    })
    const composer = makeComposer()
    const wrapper = shallowMount(ChatComposerBar, { props: { composer, chat, tabKey: "alice" } })

    expect(wrapper.find("[data-test=queue-unsent]").text()).toBe("not sent")
    await wrapper.find("[data-test=queue-send-unsent]").trigger("click")
    expect(chat.sendUnsentMessage).toHaveBeenCalledWith("alice", "c_1")
    expect(chat.interrupt).not.toHaveBeenCalled()

    await wrapper.find("button[title='Take the message back']").trigger("click")
    await flushPromises()
    expect(composer.inputText.value).toBe("hi")
    wrapper.unmount()
  })

  it("shows what else waits in the order it is taken, without actions of its own", () => {
    const chat = reactive({
      machineAwayAt: () => "",
      queuedMessagesByTab: { alice: [{ id: "u_1", eventId: "c_1", content: "hi" }] },
      waitingByTab: {
        alice: [
          { id: "e1", kind: "message", from: "bob", preview: "look here" },
          { id: "c_1", kind: "user", preview: "hi", editable: true },
          { id: "e2", kind: "channel", from: "carol", channel: "team", preview: "news" },
        ],
      },
      messagesByTab: {},
    })
    const wrapper = mount(ChatComposerBar, {
      props: { composer: makeComposer(), chat, tabKey: "alice" },
      shallow: true,
      global: { stubs: { WaitingEventRow: false } },
    })
    const events = wrapper.findAll("[data-testid='waiting-event']")
    expect(events.map((row) => row.text())).toEqual([
      "boblook herequeued",
      "#team · carolnewsqueued",
    ])
    expect(events.some((row) => row.find("button").exists())).toBe(false)
    const text = wrapper.text()
    expect(text.indexOf("look here")).toBeLessThan(text.indexOf("hi"))
    expect(wrapper.findAll("button[title='Send now (stops the current reply)']")).toHaveLength(1)
  })

  it("names the machine a message waits for, and lets it only be taken back", async () => {
    const waits = {
      id: "u_1",
      eventId: "c_1",
      content: "hi",
      waitsFor: "desk",
      waitsSince: Date.now(),
    }
    const chat = reactive({
      machineAwayAt: () => "desk",
      queuedMessagesByTab: {
        alice: [waits, { ...waits, id: "u_2", eventId: "c_2", undelivered: true }],
        bob: [{ id: "u_3", eventId: "c_3", content: "queued at the creature" }],
      },
      messagesByTab: {},
      cancelQueuedMessage: vi.fn(async () => true),
    })
    const wrapper = shallowMount(ChatComposerBar, {
      props: { composer: makeComposer(), chat, tabKey: "alice" },
    })
    expect(wrapper.find("[data-test='queue-waits']").text()).toMatch(/^waits for desk since .*\d/)
    expect(wrapper.find("[data-test='queue-undelivered']").text()).toBe("not delivered")
    const titles = () => wrapper.findAll("button[title]").map((b) => b.attributes("title"))
    const back = "Take the message back"
    expect(titles().filter((title) => title !== back)).toEqual([])
    await wrapper.findAll(`button[title='${back}']`)[0].trigger("click")
    expect(chat.cancelQueuedMessage).toHaveBeenCalledWith("alice", "c_1")

    await wrapper.setProps({ tabKey: "bob" })
    expect(wrapper.text()).toContain("queued at the creature")
    expect(titles()).toEqual([])
    wrapper.unmount()
  })

  it("does not send a message while its cancellation is pending", async () => {
    const chat = reactive({
      machineAwayAt: () => "",
      queuedMessagesByTab: {
        alice: [{ id: "u_1", eventId: "c_1", content: "hi", cancelling: true }],
      },
      messagesByTab: {},
      interrupt: vi.fn(),
    })
    const wrapper = shallowMount(ChatComposerBar, {
      props: { composer: makeComposer(), chat, tabKey: "alice" },
    })
    const button = wrapper.find("button[title='Send now (stops the current reply)']")
    expect(button.attributes("disabled")).toBeDefined()
    await button.trigger("click")
    expect(chat.interrupt).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it("only shows the queue belonging to the displayed conversation", () => {
    const wrapper = shallowMount(ChatComposerBar, {
      props: {
        composer: makeComposer(),
        chat: reactive({
          machineAwayAt: () => "",
          queuedMessagesByTab: { bob: [{ id: "u_2", content: "other" }] },
          messagesByTab: {},
        }),
        tabKey: "alice",
      },
    })
    expect(wrapper.find("button[title='Send now (stops the current reply)']").exists()).toBe(false)
    wrapper.unmount()
  })
})

describe("Stop in the place of Send on a phone", () => {
  afterEach(() => {
    density.compact = false
    vi.useRealTimers()
  })

  function sendThenStop(wait) {
    vi.useFakeTimers()
    const composer = { ...makeComposer(), send: vi.fn(), interrupt: vi.fn() }
    const chat = reactive({ machineAwayAt: () => "", queuedMessagesByTab: {}, messagesByTab: {} })
    const wrapper = shallowMount(ChatComposerBar, { props: { composer, chat, tabKey: "alice" } })
    const box = wrapper.findComponent({ name: "ChatComposer" })
    box.vm.$emit("submit")
    vi.advanceTimersByTime(wait)
    box.vm.$emit("interrupt")
    wrapper.unmount()
    return [composer.send.mock.calls.length, composer.interrupt.mock.calls.length]
  }

  it("does not stop the turn by the second tap of a double tap on Send", () => {
    density.compact = true
    expect(sendThenStop(200)).toEqual([1, 0])
    expect(sendThenStop(900)).toEqual([1, 1])
  })

  it("stops at once with a mouse", () => {
    expect(sendThenStop(50)).toEqual([1, 1])
  })
})

function mountBar({ chat, tabKey = "alice", composer = makeComposer() }) {
  const wrapper = shallowMount(ChatComposerBar, {
    props: { composer, chat, tabKey },
  })
  const textarea = { focus: vi.fn(), setSelectionRange: vi.fn() }
  const el = { textarea }
  // The stubbed ChatComposer re-runs the template ref on re-render; keep the fake element.
  Object.defineProperty(composer.composerEl, "value", {
    configurable: true,
    get: () => el,
    set: () => {},
  })
  return { wrapper, composer, textarea }
}

function queuedChat(items, cancel = () => Promise.resolve(true)) {
  return reactive({
    machineAwayAt: () => "",
    queuedMessagesByTab: { alice: items },
    messagesByTab: {},
    cancelQueuedMessage: vi.fn(cancel),
  })
}

async function clickCancel(wrapper, index = 0) {
  await wrapper.findAll("button[title='Cancel queued message']")[index].trigger("click")
  await flushPromises()
  await nextTick()
}

describe("Enter in the phone layout", () => {
  afterEach(() => Object.assign(density, { compact: false, finger: false }))

  function pressEnter(finger, init = {}) {
    Object.assign(density, { compact: true, finger })
    const composer = { ...makeComposer(), send: vi.fn() }
    const { wrapper } = mountBar({ chat: queuedChat([]), composer })
    const event = new KeyboardEvent("keydown", { key: "Enter", cancelable: true, ...init })
    wrapper.findComponent({ name: "ChatComposer" }).vm.$emit("keydown", event)
    wrapper.unmount()
    return [composer.send.mock.calls.length, event.defaultPrevented]
  }

  it("sends in a narrow window and makes a new line under a finger", () => {
    expect(pressEnter(false)).toEqual([1, true])
    expect(pressEnter(false, { shiftKey: true })).toEqual([0, false])
    expect(pressEnter(true)).toEqual([0, false])
  })
})

describe("what can be added to a message on a phone", () => {
  afterEach(() => (density.compact = false))

  function openAttach(text = "") {
    density.compact = true
    const composer = makeComposer()
    composer.inputText.value = text
    const { wrapper } = mountBar({ chat: queuedChat([]), composer })
    const el = composer.composerEl.value
    Object.assign(el, { addFiles: vi.fn(), focus: vi.fn() })
    const box = wrapper.findComponent({ name: "ChatComposer" })
    box.vm.$emit("attach")
    const sheet = () => wrapper.findComponent({ name: "AttachSheet" })
    return { wrapper, composer, el, box, sheet }
  }

  it("is asked in a sheet, and chosen files go through the composer", async () => {
    const { wrapper, el, box, sheet } = openAttach("see this")
    await nextTick()
    expect(box.props("hostAttach")).toBe(true)
    expect(sheet().props("commands")).toBe(false)
    const files = [new File(["x"], "a.png")]
    sheet().vm.$emit("files", files, "image")
    await nextTick()
    expect(el.addFiles).toHaveBeenCalledWith(files, "image")
    expect(sheet().exists()).toBe(false)
    wrapper.unmount()
  })

  it("starts a command in an empty draft", async () => {
    const { wrapper, composer, el, sheet } = openAttach()
    await nextTick()
    expect(sheet().props("commands")).toBe(true)
    sheet().vm.$emit("command")
    await flushPromises()
    expect(composer.inputText.value).toBe("/")
    expect(composer.onInputChanged).toHaveBeenCalled()
    expect(el.focus).toHaveBeenCalled()
    wrapper.unmount()
  })
})

describe("ChatComposerBar — cancelled queued message returns to the draft", () => {
  it("puts a cancelled message text into an empty draft and focuses the caret at the end", async () => {
    const chat = queuedChat([{ id: "u_1", eventId: "c_1", content: "rephrase me" }])
    const { wrapper, composer, textarea } = mountBar({ chat })

    await clickCancel(wrapper)

    expect(chat.cancelQueuedMessage).toHaveBeenCalledWith("alice", "c_1")
    expect(composer.inputText.value).toBe("rephrase me")
    expect(composer.onInputChanged).toHaveBeenCalledOnce()
    expect(textarea.focus).toHaveBeenCalledOnce()
    expect(textarea.setSelectionRange).toHaveBeenCalledWith(11, 11)
    wrapper.unmount()
  })

  it("appends a cancelled message on a new line when the draft already has text", async () => {
    const composer = makeComposer()
    composer.inputText.value = "draft"
    const chat = queuedChat([{ id: "u_1", eventId: "c_1", content: "second" }])
    const { wrapper, textarea } = mountBar({ chat, composer })

    await clickCancel(wrapper)

    expect(composer.inputText.value).toBe("draft\nsecond")
    expect(textarea.setSelectionRange).toHaveBeenCalledWith(12, 12)
    wrapper.unmount()
  })

  it("stacks consecutively cancelled messages in the order they were cancelled", async () => {
    const chat = queuedChat([
      { id: "u_1", eventId: "c_1", content: "a" },
      { id: "u_2", eventId: "c_2", content: "b" },
    ])
    const { wrapper, composer } = mountBar({ chat })

    await clickCancel(wrapper, 0)
    await clickCancel(wrapper, 1)

    expect(composer.inputText.value).toBe("a\nb")
    expect(chat.cancelQueuedMessage.mock.calls.map((call) => call[1])).toEqual(["c_1", "c_2"])
    wrapper.unmount()
  })

  it("does not add a blank line when the draft already ends with a newline", async () => {
    const composer = makeComposer()
    composer.inputText.value = "draft\n"
    const chat = queuedChat([{ id: "u_1", eventId: "c_1", content: "text" }])
    const { wrapper } = mountBar({ chat, composer })

    await clickCancel(wrapper)

    expect(composer.inputText.value).toBe("draft\ntext")
    wrapper.unmount()
  })

  it("leaves the draft untouched when the cancelled message has no text", async () => {
    const composer = makeComposer()
    composer.inputText.value = "keep"
    const chat = queuedChat([{ id: "u_1", eventId: "c_1", content: "" }])
    const { wrapper, textarea } = mountBar({ chat, composer })

    await clickCancel(wrapper)

    expect(chat.cancelQueuedMessage).toHaveBeenCalledWith("alice", "c_1")
    expect(composer.inputText.value).toBe("keep")
    expect(composer.onInputChanged).not.toHaveBeenCalled()
    expect(textarea.focus).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it("leaves the draft untouched when the cancel does not go through", async () => {
    const composer = makeComposer()
    composer.inputText.value = "keep"
    const chat = queuedChat([{ id: "u_1", eventId: "c_1", content: "gone" }], () =>
      Promise.resolve(false),
    )
    const { wrapper, textarea } = mountBar({ chat, composer })

    await clickCancel(wrapper)

    expect(composer.inputText.value).toBe("keep")
    expect(composer.onInputChanged).not.toHaveBeenCalled()
    expect(textarea.focus).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it("waits for the cancel acknowledgement before adding the text", async () => {
    let resolveCancel
    const pending = new Promise((resolve) => {
      resolveCancel = resolve
    })
    const chat = queuedChat([{ id: "u_1", eventId: "c_1", content: "late" }], () => pending)
    const { wrapper, composer, textarea } = mountBar({ chat })

    await clickCancel(wrapper)

    expect(composer.inputText.value).toBe("")
    expect(composer.onInputChanged).not.toHaveBeenCalled()
    expect(textarea.focus).not.toHaveBeenCalled()

    resolveCancel(true)
    await flushPromises()
    await nextTick()

    expect(composer.inputText.value).toBe("late")
    expect(composer.onInputChanged).toHaveBeenCalledOnce()
    expect(textarea.focus).toHaveBeenCalledOnce()
    wrapper.unmount()
  })

  it("does not restore text after the tab changes while cancelling", async () => {
    let resolveCancel
    const pending = new Promise((resolve) => {
      resolveCancel = resolve
    })
    const chat = queuedChat([{ id: "u_1", eventId: "c_1", content: "late" }], () => pending)
    const { wrapper, composer } = mountBar({ chat })

    await clickCancel(wrapper)
    await wrapper.setProps({ tabKey: "bob" })
    resolveCancel(true)
    await flushPromises()
    await nextTick()

    expect(composer.inputText.value).toBe("")
    expect(composer.onInputChanged).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it("cancels only the clicked queued message", async () => {
    const chat = queuedChat([
      { id: "u_1", eventId: "c_1", content: "a" },
      { id: "u_2", eventId: "c_2", content: "b" },
    ])
    const { wrapper } = mountBar({ chat })

    await clickCancel(wrapper, 1)

    expect(chat.cancelQueuedMessage).toHaveBeenCalledTimes(1)
    expect(chat.cancelQueuedMessage).toHaveBeenCalledWith("alice", "c_2")
    wrapper.unmount()
  })
})
