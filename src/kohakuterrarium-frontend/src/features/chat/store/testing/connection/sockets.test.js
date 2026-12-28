import { beforeEach, describe, expect, it, vi } from "vitest"
import { isReactive } from "vue"

import { sessionAPI, terrariumAPI } from "@/platform/api/api"
import { useInstancesStore } from "@/state/sessions/instances"
import { answerHistory, openChat, useFreshChat, words } from "../openChat"

useFreshChat()

const sockets = []
class FakeWebSocket {
  static CONNECTING = 0
  static OPEN = 1
  static CLOSING = 2
  static CLOSED = 3

  constructor(url) {
    Object.assign(this, { url, readyState: FakeWebSocket.CONNECTING, send: vi.fn() })
    this.close = vi.fn(() => (this.readyState = FakeWebSocket.CLOSED))
    sockets.push(this)
  }
}
beforeEach(() => {
  sockets.length = 0
  vi.stubGlobal("WebSocket", FakeWebSocket)
})

const session = (id) => ({
  ...{ id, graph_id: id, session_id: id, type: "creature" },
  ...{ creatures: [{ name: "kohaku" }], channels: [] },
})
const line = (chat, more = {}) => ({
  ...{ generation: chat._instanceGeneration, url: "ws://dashboard" },
  ...{ onOpen: vi.fn(), reconnect: vi.fn(), ...more },
})

it("stays closed for a host that connects by itself", () => {
  vi.useFakeTimers()
  const chat = openChat()
  chat.initForInstance(session("explicit"), { autoReconnect: false })
  sockets[0].onclose()
  vi.runAllTimers()
  expect(sockets).toHaveLength(1)
  expect(chat.wsStatus).toBe("closed")
})

it("connects at once to a session that runs again, however long it has tried in vain", () => {
  vi.useFakeTimers()
  const chat = openChat()
  chat.initForInstance(session("back"))
  for (let tries = 0; tries < 6; tries++) {
    sockets.at(-1).onclose()
    vi.advanceTimersByTime(10000)
  }
  sockets.at(-1).onclose()
  const before = sockets.length
  chat.initForInstance(session("back"))
  expect(sockets).toHaveLength(before + 1)
})

it("ends an edit under way without an error when the line drops, and keeps a real failure", () => {
  vi.useFakeTimers()
  const chat = openChat()
  chat._openWs(line(chat))
  // An ended operation leaves its tab behind with null.
  chat.branchOperationByTab = { done: null, running: { kind: "regenerate" } }
  chat.branchOperationErrorByTab = { done: "an earlier real failure", running: null }
  sockets[0].onerror()
  sockets[0].onclose()
  expect(chat.branchOperationErrorByTab).toEqual({ done: "an earlier real failure", running: null })
  expect(chat.branchOperationByTab.running).toBeNull()
})

it("shows all frames of one message in their order, also past one that is broken", async () => {
  answerHistory([], { messages: [] })
  vi.spyOn(console, "error").mockImplementation(() => {})
  const bee = { name: "bee", creature_id: "bee", is_privileged: true, running: true }
  const answer = { session_id: "one", name: "one", creatures: [bee], channels: [] }
  vi.spyOn(sessionAPI, "getActive").mockResolvedValueOnce(answer)
  const chat = openChat()
  chat.initForInstance(await useInstancesStore().fetchOne("one"))
  const [socket] = sockets
  expect(socket.url).toMatch(/creatures\/bee\/chat\?groups=1$/)
  socket.readyState = 1
  socket.onopen()
  const word = (content) => ({ type: "text", content, source: "bee" })
  const say = (data) => socket.onmessage({ data: JSON.stringify(data) })
  // Before its history is here, and after that.
  say({ type: "frames", frames: [{ type: "processing_start", source: "bee" }, word("One ")] })
  await vi.waitFor(() => expect(chat._historyLoaded).toBe(true))
  say({ type: "frames", frames: [word("jar "), null, word("and ")] })
  say(word("moss"))
  await vi.waitFor(() => expect(words(chat.messagesByTab.bee).join("")).toBe("One jar and moss"))
})

it("believes a new line that nothing runs, though a message was sent on the last one", () => {
  const chat = openChat({ _historyLoaded: true })
  const rests = { type: "activity", activity_type: "session_info", source: "main" }
  const greets = () => chat._onMessage({ ...rests, processing: false, work_at: 5 })
  chat._openWs(line(chat))
  greets()
  // A command: its answer was lost with the line.
  chat._expectWork("main")
  greets()
  expect(chat.processing).toBe(true)
  chat._openWs(line(chat, { url: "ws://second" }))
  greets()
  expect(chat.processing).toBe(false)
})

describe("a line that another one replaced", () => {
  it("is closed, and nothing it still says or does counts", () => {
    const chat = openChat({ _historyLoaded: true })
    chat.branchOperationByTab = { main: { type: "regenerate" } }
    const old = line(chat)
    chat._openWs(old)
    chat._openWs(line(chat, { url: "ws://second" }))
    const [first, second] = sockets
    expect(first.close).toHaveBeenCalledOnce()

    first.onopen()
    first.onmessage({ data: JSON.stringify({ type: "text", source: "main", content: "late" }) })
    first.onerror(new Event("error"))
    first.onclose()

    expect(old.onOpen).not.toHaveBeenCalled()
    expect(old.reconnect).not.toHaveBeenCalled()
    expect(chat.messagesByTab.main).toEqual([])
    expect(chat.branchOperationByTab.main).toEqual({ type: "regenerate" })
    expect(chat._ws).toBe(second)
    // The page reads every frame through it: a reactive copy costs a proxy each time.
    expect(isReactive(chat._ws)).toBe(false)
  })

  it("does not let frames through before the history of the new one is here", async () => {
    const chat = openChat()
    const loads = []
    vi.spyOn(chat, "_loadHistory").mockImplementation(
      () => new Promise((resolve) => loads.push(resolve)),
    )
    for (const nth of [0, 1]) {
      chat._connectTerrarium("g1", chat._instanceGeneration)
      sockets[nth].onopen()
    }
    sockets[1].onmessage({ data: JSON.stringify({ type: "text", source: "main", content: "hi" }) })
    loads[0]()
    await new Promise((resolve) => setTimeout(resolve))
    expect(chat.messagesByTab.main).toEqual([])
    loads[1]()
    await vi.waitFor(() => expect(words(chat.messagesByTab.main)).toEqual(["hi"]))
  })
})

describe("the conversation that is shown before its connection is open", () => {
  const AT = { turn_index: 1, branch_id: 1 }
  const asked = (words) => [
    { type: "user_message", content: "hi" },
    { type: "processing_start" },
    ...words.map((content, chunk_seq) => ({ type: "text_chunk", content, chunk_seq })),
  ]
  /** The record as it is once `words` were written, each of them at its own place in the log. */
  const record = (...words) => {
    const events = asked(words).map((one, at) => ({
      ...{ ...one, ...AT, event_id: at + 1, _history_key: `e:${at + 1}` },
    }))
    const page = { version: 1, stream: "events", history_id: "h1", before: null }
    return {
      ...{ events, messages: [], live_job_ids: [], is_processing: true },
      history_page: {
        ...{ ...page, after: `a${events.length}` },
        ...{ has_older: false, has_newer: false, reset_required: false },
      },
      live: { position: events.length, text: "", ...AT },
    }
  }

  it.each(["here", "still on its way"])(
    "has each word once when the connection opens and it is %s",
    async (state) => {
      const gives = []
      vi.spyOn(terrariumAPI, "getHistoryPage").mockImplementation(
        () => new Promise((resolve) => gives.push(resolve)),
      )
      const chat = openChat()
      chat.initForInstance(session("g1"))
      const shown = () => words(chat.messagesByTab.kohaku)
      await vi.waitFor(() => expect(gives).toHaveLength(1))
      const [socket] = sockets
      const open = () => {
        socket.readyState = 1
        socket.onopen()
      }
      if (state === "here") {
        gives[0](record("one "))
        await vi.waitFor(() => expect(shown()).toEqual(["hi", "one "]))
        open()
      } else {
        open()
        gives[0](record("one "))
      }
      await vi.waitFor(() => expect(gives).toHaveLength(2))
      // "two " was written before the server followed this page: no frame brings it.
      const say = (content, log_position) =>
        socket.onmessage({
          data: JSON.stringify({ type: "text", source: "kohaku", content, log_position, ...AT }),
        })
      say("three ", 5)
      say("four", 6)
      gives[1](record("one ", "two ", "three "))
      await vi.waitFor(() => expect(chat._historyLoaded).toBe(true))
      expect(shown()).toEqual(["hi", "one two three four"])
    },
  )
})
