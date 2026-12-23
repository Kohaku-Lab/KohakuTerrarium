import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { useChatStore } from "./chat.js"

let sockets
let chat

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
