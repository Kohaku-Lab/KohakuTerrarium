import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { _replayEvents, useChatStore } from "@/features/chat/store/chat.js"
import { answerGiven } from "@/features/questions/answerGiven"
import { terrariumAPI } from "@/platform/api/api"

const ALICE = {
  id: "graph_2",
  graph_id: "graph_2",
  type: "terrarium",
  creatures: [{ name: "alice" }],
}

let sockets
let chat

/** The page is closed as it is and opened again; it shows the session of `ALICE`. */
function openAgain() {
  chat._cancelReconnect()
  setActivePinia(createPinia())
  chat = useChatStore()
  chat.initForInstance(ALICE)
}

/** Connect as a session does; the history is empty and loads at once. */
function connect() {
  chat._openWs({
    generation: chat._instanceGeneration,
    path: "/ws/chat",
    onOpen: () => chat._flushWsBuffer(chat._instanceGeneration),
    reconnect: connect,
  })
}

const last = () => sockets.at(-1)
/** The ids of the messages a socket carried. */
const carried = (socket) =>
  socket.send.mock.calls
    .map(([frame]) => JSON.parse(frame))
    .filter((frame) => frame.type === "input")
    .map((frame) => frame.content[0].text)
const queue = () => chat.queuedMessagesByTab.alice || []

function open() {
  last().readyState = 1
  last().onopen()
}

function lose(code = 1006) {
  last().readyState = 3
  last().onclose({ code, reason: "" })
  vi.advanceTimersByTime(10_000)
}

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  vi.useFakeTimers()
  sockets = []
  vi.stubGlobal(
    "WebSocket",
    class {
      static OPEN = 1
      readyState = 0
      close = vi.fn()
      send = vi.fn()
      constructor() {
        sockets.push(this)
      }
    },
  )
  vi.spyOn(terrariumAPI, "getHistoryPage").mockResolvedValue({ events: [], messages: [] })
  chat = useChatStore()
  chat._instanceId = chat._instanceGraphId = "graph_1"
  chat.tabs = ["alice"]
  chat.activeTab = "alice"
  chat.messagesByTab = { alice: [] }
  connect()
  open()
})

afterEach(() => {
  chat._cancelReconnect()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

it("holds what is said before the first connection and sends it once, in order", async () => {
  chat.initForInstance(ALICE)
  await chat.send("one", { tab: "alice" })
  await chat.send("two", { tab: "alice" })
  expect(chat.messagesByTab.alice).toMatchObject([{ content: "one" }])
  expect(carried(last())).toEqual([])
  // The first try does not get through; what is said meanwhile waits too.
  lose()
  await chat.send("three", { tab: "alice" })
  open()
  await vi.waitFor(() => expect(carried(last())).toEqual(["one", "two", "three"]))
  // Also after a connection that worked; until the next one it can be taken back.
  lose()
  await chat.send("four", { tab: "alice" })
  await chat.send("five", { tab: "alice" })
  const waiting = queue().slice(-2)
  expect(waiting).toMatchObject([{ content: "four", awaitsLink: true }, { content: "five" }])
  expect(await chat.cancelQueuedMessage("alice", waiting[1].eventId)).toBe(true)
  open()
  await vi.waitFor(() => expect(carried(last()).at(-1)).toBe("four"))
})

it("sends what waits although the history asked for before the connection never comes", async () => {
  const read = terrariumAPI.getHistoryPage
  read.mockReset().mockImplementationOnce(() => new Promise(() => {}))
  read.mockResolvedValue({ events: [], messages: [] })
  chat.initForInstance(ALICE)
  await chat.send("one", { tab: "alice" })
  open()
  await vi.advanceTimersByTimeAsync(2000)
  expect(carried(last())).toEqual(["one"])
})

describe("a message whose connection ends before the server answers it", () => {
  it("goes over the next connection, before what is typed later, until it is answered", async () => {
    await chat.send("one")
    lose()
    // Open, but the history is not loaded yet.
    last().readyState = 1
    await chat.send("two")
    expect(carried(last())).toEqual([])
    open()
    expect(carried(last())).toEqual(["one", "two"])

    const [{ event_id }] = last()
      .send.mock.calls.map(([frame]) => JSON.parse(frame))
      .slice(-2)
    const answer = { type: "user_input", source: "alice", content: "one", event_id }
    last().onmessage({ data: JSON.stringify(answer) })
    lose()
    open()
    expect(carried(last())).toEqual(["two"])
  })

  it("goes over another one when its own never says anything", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("{}")),
    )
    const [mute] = sockets
    await chat.send("one")
    expect(carried(mute)).toEqual(["one"])
    await vi.advanceTimersByTimeAsync(60_000)
    expect(last()).not.toBe(mute)
    open()
    expect(carried(last())).toEqual(["one"])
  })

  it("waits no more once the history has it, though the server's word for it was lost", async () => {
    lose()
    await chat.send("one")
    expect(queue()).toMatchObject([{ content: "one", awaitsLink: true }])
    const [{ eventId }] = queue()
    open()
    // The answer comes while the page reads the history, and the connection ends before it is shown.
    chat._heldFramesByTab.alice = []
    const answer = { type: "user_input", source: "alice", content: "one", event_id: eventId }
    last().onmessage({ data: JSON.stringify(answer) })
    lose()
    chat.messagesByTab.alice = [{ id: "u1", role: "user", content: "one", eventId }]
    open()
    expect(queue()).toEqual([])
    expect(carried(last())).toEqual([])
  })

  it("waits no more once the history says a question took it for its answer", async () => {
    lose()
    await chat.send("the amber one")
    const [{ eventId }] = queue()
    const ask = { type: "widget", turn_index: 1, branch_id: 1, widget_id: "q_1-1" }
    const spec = { question_id: "q_1", number: 1, title: "Which colour?", wait: true }
    const close = { reason: "replied", action_id: "submit", values: { text: "the amber one" } }
    chat.messagesByTab.alice = _replayEvents(
      [],
      [
        { type: "user_message", turn_index: 1, branch_id: 1, content: "ask me", event_id: 1 },
        { ...ask, event_id: 2, interactive: true, renderer: "kt.ask_text", spec },
        { ...ask, ...close, type: "widget_close", event_id: 3, input_id: eventId },
      ],
    ).messages
    open()
    expect(queue()).toEqual([])
    expect(carried(last())).toEqual([])
  })

  it("stands as not sent when it is too large, and is not tried again by itself", async () => {
    await chat.send("a very large picture")
    lose(1009)
    open()
    expect(carried(last())).toEqual([])
    expect(chat.messagesByTab.alice).toEqual([])
    expect(queue()).toMatchObject([{ content: "a very large picture", unsent: true }])

    // The user makes it smaller and sends it; a later message does not wait for it.
    const { eventId } = queue()[0]
    chat.editQueuedMessage("alice", eventId, "a small picture")
    chat.sendUnsentMessage("alice", eventId)
    expect(carried(last())).toEqual(["a small picture"])
  })

  it("stands as not sent after many connections, and can be taken back", async () => {
    await chat.send("hello")
    for (let i = 0; i < 40 && !queue().length; i++) {
      lose()
      open()
    }
    expect(queue()).toMatchObject([{ content: "hello", unsent: true }])
    expect(await chat.cancelQueuedMessage("alice", queue()[0].eventId)).toBe(true)
    expect(queue()).toEqual([])
    lose()
    open()
    expect(carried(last())).toEqual([])
  })
})

describe("a message whose page is closed before the server answers it", () => {
  const PICTURE = { type: "image_url", image_url: { url: "data:image/png;base64,AAAA" } }

  it("stands as not sent when the session is opened again, until it is sent or taken back", async () => {
    chat.initForInstance(ALICE)
    await chat.send([{ type: "text", text: "look" }, PICTURE], { tab: "alice" })
    await chat.send("never mind", { tab: "alice" })
    openAgain()
    open()
    await vi.waitFor(() => expect(queue()).toHaveLength(2))
    expect(queue()).toMatchObject([
      { content: "look", unsent: true },
      { content: "never mind", unsent: true },
    ])
    expect(carried(last())).toEqual([])
    const [look, mind] = queue().map((row) => row.eventId)
    expect(await chat.cancelQueuedMessage("alice", mind)).toBe(true)
    chat.editQueuedMessage("alice", look, [{ type: "text", text: "look here" }, PICTURE])

    openAgain()
    open()
    await vi.waitFor(() => expect(queue()).toMatchObject([{ content: "look here" }]))
    chat.sendUnsentMessage("alice", look)
    const [frame] = last()
      .send.mock.calls.map(([sent]) => JSON.parse(sent))
      .slice(-1)
    expect(frame).toMatchObject({ type: "input", target: "alice", event_id: look })
    expect(frame.content[1]).toEqual(PICTURE)
    const answer = { type: "user_input", source: "alice", content: frame.content, event_id: look }
    last().onmessage({ data: JSON.stringify(answer) })

    openAgain()
    open()
    await vi.waitFor(() => expect(chat._historyLoaded).toBe(true))
    expect(queue()).toEqual([])
  })

  it("is forgotten when the server had it all the same", async () => {
    chat.initForInstance(ALICE)
    open()
    await vi.waitFor(() => expect(chat._historyLoaded).toBe(true))
    await chat.send("hello", { tab: "alice" })
    const [{ event_id }] = last()
      .send.mock.calls.map(([sent]) => JSON.parse(sent))
      .slice(-1)
    const said = { type: "user_message", turn_index: 1, branch_id: 1, content: "hello" }
    vi.spyOn(terrariumAPI, "getHistoryPage").mockResolvedValue({
      events: [{ ...said, event_id: 1, pending_id: event_id, _history_key: "e:1" }],
      messages: [],
      history_page: { version: 1, stream: "events", history_id: "h1", before: "b1", after: "a1" },
      live_job_ids: [],
      is_processing: false,
    })
    openAgain()
    open()
    await vi.waitFor(() => expect(chat.messagesByTab.alice).toHaveLength(1))
    expect(queue()).toEqual([])
    vi.restoreAllMocks()
    openAgain()
    open()
    await vi.waitFor(() => expect(chat._historyLoaded).toBe(true))
    expect(queue()).toEqual([])
  })

  it("keeps its words when the device has no room for its picture", async () => {
    chat.initForInstance(ALICE)
    const large = {
      type: "image_url",
      image_url: { url: `data:image/png;base64,${"A".repeat(6e6)}` },
    }
    await chat.send([{ type: "text", text: "look" }, large], { tab: "alice" })
    openAgain()
    open()
    await vi.waitFor(() => expect(queue()).toMatchObject([{ content: "look", unsent: true }]))
  })
})

describe("a change of a queued message whose connection is gone", () => {
  const waits = (...ids) => ({
    type: "activity",
    source: "alice",
    activity_type: "event_queue",
    waiting: ids.map((id) => ({ id, kind: "user", preview: "hello", editable: true })),
  })
  const tell = (message) => last().onmessage({ data: JSON.stringify(message) })
  const asked = (type) =>
    last()
      .send.mock.calls.map(([frame]) => JSON.parse(frame))
      .filter((frame) => frame.type === type)
  /** The connection is back and says what waits at the server. */
  function back(...ids) {
    last().readyState = 1
    tell(waits(...ids))
    last().onopen()
  }
  async function queued() {
    chat.processingByTab = { alice: true }
    await chat.send("hello")
    const { eventId } = queue()[0]
    tell({ type: "input_queued", source: "alice", event_id: eventId })
    tell(waits(eventId))
    return eventId
  }
  /** What `promise` has come to by the time it is asked, "open" before that. */
  function ends(promise) {
    let end = "open"
    promise.then((value) => (end = value))
    return async () => {
      await vi.advanceTimersByTimeAsync(0)
      return end
    }
  }

  it("is asked for once there is a connection, and the row stays until then", async () => {
    const id = await queued()
    lose()
    const outcome = ends(chat.cancelQueuedMessage("alice", id))
    expect(queue()).toMatchObject([{ content: "hello", cancelling: true }])
    back(id)
    expect(asked("input_cancel")).toHaveLength(1)
    expect(await outcome()).toBe("open")
    tell({ type: "input_cancel_ack", source: "alice", event_id: id, status: "cancelled" })
    expect(await outcome()).toBe(true)
    expect(queue()).toEqual([])
  })

  it("is told as made when only the answer was lost", async () => {
    const id = await queued()
    const outcome = ends(chat.cancelQueuedMessage("alice", id))
    lose()
    back()
    expect(await outcome()).toBe(true)
    expect(queue()).toEqual([])
  })

  it.each([
    ["input_cancel", (id) => chat.cancelQueuedMessage("alice", id)],
    ["input_edit", (id) => chat.editQueuedMessage("alice", id, "hello again")],
  ])("is told as too late when the message was said meanwhile: %s", async (type, change) => {
    const id = await queued()
    lose()
    const outcome = ends(change(id))
    last().readyState = 1
    const said = { activity_type: "user_input_injected", content: "hello", event_id: id }
    tell({ type: "activity", source: "alice", ...said })
    back()
    expect(asked(type)).toEqual([])
    expect(await outcome()).toBe(false)
  })
})

describe("an answer given without a connection", () => {
  const GREEN = { repliedActionId: "submit", repliedValues: { text: "Green" } }
  const question = () => ({
    id: "w1",
    role: "ui_event",
    eventId: "ev_1",
    interactive: true,
    payload: { prompt: "Which colour?" },
  })
  const answers = (socket) =>
    socket.send.mock.calls
      .map(([frame]) => JSON.parse(frame))
      .filter((frame) => frame.type === "ui_reply")
  /** Answer in the session of `ALICE` while nothing is connected. */
  const answerWithoutConnection = () => {
    chat.initForInstance(ALICE)
    chat.messagesByTab.alice = [question()]
    expect(chat.submitUIReply("alice", "ev_1", "submit", { text: "Green" })).toBe(true)
    expect(chat.answersOut).toMatchObject({ ev_1: { tab: "alice", ended: false } })
  }
  const historyHas = (message) =>
    vi.spyOn(chat, "_loadHistory").mockImplementation(async () => {
      chat.messagesByTab.alice = message ? [message] : []
      return true
    })
  async function connected() {
    open()
    await vi.waitFor(() => expect(chat._historyLoaded).toBe(true))
  }
  const ack = (status) => {
    const frame = { type: "ui_reply_ack", source: "alice", event_id: "ev_1", status }
    last().onmessage({ data: JSON.stringify(frame) })
  }

  afterEach(() => vi.restoreAllMocks())

  describe.each([
    ["the page stays open", () => {}],
    ["the page is closed and opened again", openAgain],
  ])("when %s", (_, meanwhile) => {
    it.each([
      ["is sent when the question is open", {}, 1, false],
      ["is not sent twice when it had arrived", { replied: true, ...GREEN }, 0, false],
      [
        "is not sent when another answer counted",
        { replied: true, repliedActionId: "no" },
        0,
        true,
      ],
      ["is not sent when the question is withdrawn", { cancelled: true }, 0, true],
    ])("%s", async (_, state, times, ended) => {
      answerWithoutConnection()
      meanwhile()
      historyHas({ ...question(), ...state })
      await connected()
      expect(answers(last())).toHaveLength(times)
      expect(chat.answersOut).toEqual(ended ? { ev_1: expect.objectContaining({ ended }) } : {})
    })
  })

  it("that nobody waits for any more is told until the user closes it", async () => {
    answerWithoutConnection()
    openAgain()
    // The question is older than the part of the history that is read.
    historyHas(null)
    await connected()
    expect(answers(last())).toMatchObject([{ target: "alice", values: { text: "Green" } }])
    ack("unknown")
    const told = { ev_1: { ended: true, about: "Which colour?", ...GREEN } }
    expect(chat.answersOut).toMatchObject(told)

    openAgain()
    expect(chat.answersOut).toMatchObject(told)
    historyHas(null)
    await connected()
    expect(answers(last())).toEqual([])
    chat.takeAnswerBack("ev_1")
    openAgain()
    expect(chat.answersOut).toEqual({})
  })

  it.each([
    ["submit", { text: "Green" }, {}, "Green"],
    ["submit", { selected: ["b"] }, { options: [{ id: "b", label: "Blue" }] }, "Blue"],
    ["allow", {}, { options: [{ id: "allow", label: "Allow once" }] }, "Allow once"],
    ["save", { name: "Ada", age: 7 }, {}, "Ada"],
    ["submit", {}, {}, "your answer"],
  ])("is named as the user said it: %s %j", (action, values, payload, words) => {
    const said = (key) => (key === "question.yourAnswer" ? "your answer" : key)
    const answer = { repliedActionId: action, repliedValues: values }
    expect(answerGiven(payload, answer, said)).toBe(words)
  })

  it("is forgotten by the device once the server has it", async () => {
    answerWithoutConnection()
    historyHas(question())
    await connected()
    ack("accepted")
    openAgain()
    historyHas(question())
    await connected()
    expect(answers(last())).toEqual([])
  })
})
