import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { _replayEvents, useChatStore } from "./chat.js"
import { isMediaPinned } from "@/features/chat/tools/pinnedMedia.js"
import { isOpenQuestion, widgetFromMessage } from "@/state/message/widgetModel"
import { registerWidgetRenderer, unregisterWidgetRenderer } from "@/ext/kinds/chat/widgets"

let storage
beforeEach(() => {
  storage = new Map()
  vi.stubGlobal("localStorage", {
    getItem: (k) => (storage.has(k) ? storage.get(k) : null),
    setItem: (k, v) => storage.set(k, String(v)),
    removeItem: (k) => storage.delete(k),
    clear: () => storage.clear(),
    get length() {
      return storage.size
    },
    key: (i) => Array.from(storage.keys())[i] ?? null,
  })
  setActivePinia(createPinia())
})

afterEach(() => {
  vi.useRealTimers()
})

function store() {
  const chat = useChatStore()
  chat.messagesByTab = { main: [] }
  chat.tabs = ["main"]
  const sent = []
  chat._ws = { readyState: WebSocket.OPEN, send: (raw) => sent.push(JSON.parse(raw)) }
  return { chat, sent }
}

const legacyConfirm = {
  type: "widget",
  source: "main",
  event_id: "w_c1",
  surface: "chat",
  interactive: true,
  payload: {
    renderer: "kt.confirm",
    version: 1,
    title: "",
    spec: { prompt: "Allow bash?", options: [{ id: "allow" }, { id: "deny" }] },
    state: {},
    fallback: "Allow bash?",
    routing: "drop",
  },
}

describe("chat store: pearl versions", () => {
  const made = (id, extra = {}) => ({
    type: "pearl_version",
    source: "main",
    pearl_id: "w1",
    version_id: id,
    kind: "page",
    title: "Plan",
    surface: "canvas",
    change: { kind: "made" },
    ...extra,
  })

  it("adds one card per version and marks the list as changed each time", () => {
    const { chat } = store()
    chat._onMessage(made("v1"))
    chat._onMessage(made("v1"))
    chat._onMessage(made("v2", { change: { kind: "edited", edits: 2 } }))
    const cards = chat.messagesByTab.main.filter((m) => m.role === "pearl")
    expect(cards.map((m) => [m.pearlId, m.versionId, m.change.kind])).toEqual([
      ["w1", "v1", "made"],
      ["w1", "v2", "edited"],
    ])
    expect(chat.pearlRevisionByTab.main).toBe(3)
    const deletion = made("v3", { change: { kind: "deleted" } })
    chat._onMessage(deletion)
    expect(chat.messagesByTab.main.filter((m) => m.role === "pearl")).toHaveLength(2)
    expect(chat.pearlRevisionByTab.main).toBe(4)
    const history = [made("v1"), deletion].map((event, i) => ({ ...event, event_id: i + 1 }))
    expect(_replayEvents([], history).messages.map((m) => m.versionId)).toEqual(["v1"])
  })

  it("adds no card for a branch that is not on view, but still re-reads the list", () => {
    const { chat } = store()
    chat._browsedBranchByTab = { main: true }
    chat.branchViewByTab = { main: { 2: 1 } }
    const matches = vi.spyOn(chat, "_frameMatchesViewedBranch").mockReturnValue(false)
    chat._onMessage(made("v3", { turn_index: 2, branch_id: 2 }))
    expect(matches).toHaveBeenCalled()
    expect(chat.messagesByTab.main).toEqual([])
    expect(chat.pearlRevisionByTab.main).toBe(1)
  })

  it("replays the cards from history with the same ids", () => {
    const { messages } = _replayEvents(
      [],
      [
        { ...made("v1"), event_id: 1, turn_index: 1, branch_id: 1, ts: 5 },
        { ...made(""), event_id: 2, turn_index: 1, branch_id: 1 },
      ],
    )
    const cards = messages.filter((m) => m.role === "pearl")
    expect(cards.map((m) => m.id)).toEqual(["pearl_v1"])
    expect(cards[0].timestamp).toBe(new Date(5000).toISOString())
  })
})

describe("chat store: pictures recorded before a call named its version", () => {
  const url = (path) => `/api/sessions/s1/artifacts/${path}`
  const replayed = (card, call) =>
    _replayEvents(
      [],
      [
        { type: "processing_start" },
        { type: "tool_call", name: call.name, call_id: "c1", args: {} },
        ...(card ? [{ type: "pearl_version", kind: "image", version_id: "v1", ...card }] : []),
        { type: "tool_result", call_id: "c1", output: "", ...call },
      ].map((event, i) => ({ turn_index: 1, branch_id: 1, ...event, event_id: i + 1 })),
    ).messages
  const canvasCall = (path) => ({
    name: "canvas",
    canvas_preview: { kind: "image", content: url(path) },
  })
  const callOf = (messages) => messages.flatMap((m) => m.parts || []).find((p) => p.jobId === "c1")

  it.each([
    ["its card shows it", { artifact: "canvas_images/a b.png" }, "canvas_images/a%20b.png", false],
    ["it has no card", null, "canvas_images/a.png", true],
    ["the card is of another", { artifact: "canvas_images/b.png" }, "canvas_images/a.png", true],
  ])("a canvas picture stands in the call unless %s", (_, card, path, inCall) => {
    const call = callOf(replayed(card && { pearl_id: "i1", ...card }, canvasCall(path)))
    expect(isMediaPinned(call, true)).toBe(inCall)
  })

  it.each([
    ["generated", "generated_images/a.png", { kind: "edited" }, "chat"],
    ["restored", "generated_images/a.png", { kind: "restored", from: "v0" }, "canvas"],
    ["changed on the canvas", "canvas_images/a.png", { kind: "edited" }, "canvas"],
  ])("the card of a picture that was %s", (_, artifact, change, surface) => {
    const messages = replayed(
      { pearl_id: "i1", artifact, change, surface: "canvas" },
      { name: "image_gen" },
    )
    expect(messages.find((m) => m.role === "pearl").surface).toBe(surface)
  })
})

describe("chat store: legacy kinds as widget frames", () => {
  it("renders a legacy widget as a ui_event message with the spec as payload", () => {
    const { chat } = store()
    chat._onMessage(legacyConfirm)
    const [msg] = chat.messagesByTab.main
    expect(msg.role).toBe("ui_event")
    expect(msg.uiEventType).toBe("confirm")
    expect(msg.eventId).toBe("w_c1")
    expect(msg.payload.prompt).toBe("Allow bash?")
    expect(msg.viaWidget).toBe(true)
    expect(msg.interactive).toBe(true)
  })

  it("replies with widget_msg (name = action id) and marks the message answered", () => {
    const { chat, sent } = store()
    chat._onMessage(legacyConfirm)
    expect(chat.submitUIReply("main", "w_c1", "allow", {})).toBe(true)
    expect(sent).toHaveLength(1)
    expect(sent[0]).toMatchObject({
      type: "widget_msg",
      target: "main",
      event_id: "w_c1",
      name: "allow",
      data: {},
      origin: "renderer",
    })
    expect(sent[0].type).not.toBe("ui_reply")
    const [msg] = chat.messagesByTab.main
    expect(msg.replied).toBe(true)
    expect(msg.repliedActionId).toBe("allow")
  })

  it("still sends ui_reply for an event that arrived as an old frame", () => {
    const { chat, sent } = store()
    chat._onMessage({
      ...legacyConfirm.payload.spec,
      type: "confirm",
      source: "main",
      event_id: "ev_old",
      interactive: true,
      payload: legacyConfirm.payload.spec,
    })
    chat.submitUIReply("main", "ev_old", "deny", {})
    expect(sent[0].type).toBe("ui_reply")
    expect(sent[0].action_id).toBe("deny")
  })

  it("maps widget_ack statuses like ui_reply_ack", () => {
    const { chat } = store()
    chat._onMessage(legacyConfirm)
    const [msg] = chat.messagesByTab.main
    chat.submitUIReply("main", "w_c1", "allow", {})
    chat._onMessage({
      type: "widget_ack",
      source: "main",
      event_id: "w_c1",
      kind: "message",
      status: "rate_limited",
    })
    expect(msg.replied).toBe(false)
    expect(msg.repliedActionId).toBe("")

    chat.submitUIReply("main", "w_c1", "allow", {})
    chat._onMessage({
      type: "widget_ack",
      source: "main",
      event_id: "w_c1",
      kind: "message",
      status: "unknown",
    })
    // Nobody waits for the answer any more, so nobody got it.
    expect(msg).toMatchObject({ cancelled: true, replied: false, repliedActionId: "" })
  })

  it.each([
    ["cancelled", { cancelled: true, timedOut: false }],
    ["timeout", { cancelled: false, timedOut: true }],
  ])(
    "an answer too late for a question that ended by %s is not shown as given",
    (reason, ended) => {
      const { chat } = store()
      chat._onMessage(legacyConfirm)
      const [msg] = chat.messagesByTab.main
      chat.submitUIReply("main", "w_c1", "allow", {})
      chat._onMessage({
        type: "widget_close",
        source: "main",
        event_id: "w_c1",
        payload: { reason },
      })
      for (const type of ["widget_ack", "ui_reply_ack"]) {
        chat._onMessage({ type, source: "main", event_id: "w_c1", status: "unknown" })
        expect(msg).toMatchObject({
          replied: false,
          superseded: false,
          repliedActionId: "",
          ...ended,
        })
      }
      expect(isOpenQuestion(msg)).toBe(false)
    },
  )

  describe("two answers to one question", () => {
    const at = { source: "main", event_id: "w_q" }
    const answered = (text) => ({
      ...at,
      type: "widget_close",
      payload: { reason: "replied", action_id: "submit", values: { text } },
    })
    const ack = (status) => ({ ...at, type: "widget_ack", kind: "message", status })
    const oldAck = (status) => ({ ...at, type: "ui_reply_ack", status })

    /** The question once "mine" was sent as its answer and `frames` came. */
    function after(...frames) {
      const { chat } = store()
      const payload = { renderer: "kt.ask_text", spec: { prompt: "?" } }
      chat._onMessage({ ...at, type: "widget", interactive: true, payload })
      chat.submitUIReply("main", "w_q", "submit", { text: "mine" })
      for (const frame of frames) chat._onMessage(frame)
      return chat.messagesByTab.main[0]
    }
    const theirs = {
      replied: false,
      superseded: true,
      cancelled: false,
      repliedActionId: "submit",
      repliedValues: { text: "theirs" },
    }

    it.each([
      ["superseded", ack],
      ["unknown", ack],
      ["superseded", oldAck],
      ["unknown", oldAck],
    ])("shows the one that counted, not the user's own (%s)", (status, told) => {
      expect(after(answered("theirs"))).toMatchObject(theirs)
      expect(after(answered("theirs"), told(status))).toMatchObject(theirs)
      expect(after(told(status), answered("theirs"))).toMatchObject(theirs)
    })

    it.each([ack, oldAck])("shows none while only that much is known", (told) => {
      const shown = { ...theirs, repliedActionId: "", repliedValues: null }
      expect(after(told("superseded"))).toMatchObject(shown)
    })

    it.each([ack, oldAck])("keeps the user's own when that one counted", (told) => {
      const ours = { replied: true, superseded: false, repliedValues: { text: "mine" } }
      expect(after(answered("mine"))).toMatchObject(ours)
      // Pressed twice: the second is late.
      for (const late of ["superseded", "unknown"]) {
        expect(after(answered("mine"), told("accepted"), told(late))).toMatchObject(ours)
        expect(after(told("accepted"), told(late))).toMatchObject(ours)
      }
    })
  })

  it("widget_close marks timed out or answered elsewhere, never over our own answer", () => {
    const { chat } = store()
    chat._onMessage(legacyConfirm)
    chat._onMessage({ ...legacyConfirm, event_id: "w_c2" })
    chat._onMessage({ ...legacyConfirm, event_id: "w_c3" })
    const [one, two, three] = chat.messagesByTab.main
    chat._onMessage({
      type: "widget_close",
      source: "main",
      event_id: "w_c1",
      payload: { reason: "timeout" },
    })
    chat._onMessage({
      type: "widget_close",
      source: "main",
      event_id: "w_c2",
      payload: { reason: "replied", action_id: "deny", values: { why: "no" } },
    })
    chat.submitUIReply("main", "w_c3", "allow", {})
    chat._onMessage({
      type: "widget_close",
      source: "main",
      event_id: "w_c3",
      payload: { reason: "replied" },
    })
    expect(one.timedOut).toBe(true)
    expect(two).toMatchObject({
      superseded: true,
      replied: false,
      repliedActionId: "deny",
      repliedValues: { why: "no" },
    })
    expect(three.replied).toBe(true)
    expect(three.superseded).toBe(false)
  })

  it("a question nobody waits for any more is cancelled, not answered elsewhere", () => {
    const { chat } = store()
    chat._onMessage(legacyConfirm)
    const [question] = chat.messagesByTab.main
    expect(isOpenQuestion(question)).toBe(true)
    chat._onMessage({
      type: "widget_close",
      source: "main",
      event_id: "w_c1",
      payload: { reason: "cancelled" },
    })
    expect(question).toMatchObject({ cancelled: true, superseded: false, timedOut: false })
    expect(isOpenQuestion(question)).toBe(false)
    expect(widgetFromMessage(question)).toMatchObject({ awaiting: false, closed: true })
  })

  it("a progress update replaces the spec", () => {
    const { chat } = store()
    chat._onMessage({
      type: "widget",
      source: "main",
      event_id: "w_p",
      payload: { renderer: "kt.progress", spec: { label: "indexing", value: 0, max: 10 } },
    })
    chat._onMessage({
      type: "widget",
      source: "main",
      event_id: "w_p",
      update_target: "w_p",
      payload: { spec: { label: "indexing", value: 5, max: 10 } },
    })
    const list = chat.messagesByTab.main
    expect(list).toHaveLength(1)
    expect(list[0].payload).toEqual({ label: "indexing", value: 5, max: 10 })
  })
})

describe("chat store: generic widgets", () => {
  const appFrame = {
    type: "widget",
    source: "main",
    event_id: "w_a",
    surface: "canvas",
    interactive: true,
    payload: {
      renderer: "pkg.board",
      version: 1,
      title: "Board",
      spec: { cells: 9 },
      state: { turn: "x" },
      fallback: "Board (open in web UI)",
      routing: "agent",
    },
  }

  it("adds a widget message and patches it by update_target", () => {
    const { chat } = store()
    chat._onMessage(appFrame)
    const [msg] = chat.messagesByTab.main
    expect(msg).toMatchObject({
      role: "widget",
      eventId: "w_a",
      renderer: "pkg.board",
      title: "Board",
      surface: "canvas",
      interactive: true,
    })
    chat._onMessage({
      type: "widget",
      source: "main",
      event_id: "w_a",
      update_target: "w_a",
      payload: { state: { winner: "o" }, title: "Board 2" },
    })
    expect(msg.state).toEqual({ turn: "x", winner: "o" })
    expect(msg.title).toBe("Board 2")
    expect(msg.spec).toEqual({ cells: 9 })
    chat._onMessage({
      type: "widget",
      source: "main",
      event_id: "w_a",
      update_target: "w_a",
      payload: { spec: { cells: 16 } },
    })
    expect(msg.spec).toEqual({ cells: 16 })
  })

  it("ignores a duplicate open and an update for an unknown widget", () => {
    const { chat } = store()
    chat._onMessage(appFrame)
    chat._onMessage(appFrame)
    chat._onMessage({
      type: "widget",
      source: "main",
      update_target: "w_missing",
      payload: { state: {} },
    })
    expect(chat.messagesByTab.main).toHaveLength(1)
  })

  it("widget_state replaces state, widget_close closes, widget_ack is kept", () => {
    const { chat } = store()
    chat._onMessage(appFrame)
    const [msg] = chat.messagesByTab.main
    chat._onMessage({ type: "widget_state", source: "main", event_id: "w_a", state: { turn: "o" } })
    expect(msg.state).toEqual({ turn: "o" })
    chat._onMessage({
      type: "widget_ack",
      source: "main",
      event_id: "w_a",
      kind: "message",
      status: "rate_limited",
    })
    expect(msg.lastAck).toEqual({ kind: "message", status: "rate_limited" })
    chat._onMessage({ type: "widget_close", source: "main", event_id: "w_a" })
    expect(msg.closed).toBe(true)
  })

  it("sends widget_msg and debounces widget_state per widget", () => {
    vi.useFakeTimers()
    const { chat, sent } = store()
    chat._onMessage(appFrame)
    chat.submitWidgetMessage("main", "w_a", "move", { cell: 4 })
    expect(sent.at(-1)).toMatchObject({
      type: "widget_msg",
      event_id: "w_a",
      name: "move",
      data: { cell: 4 },
      origin: "renderer",
    })

    chat.setWidgetState("main", "w_a", { a: 1 })
    chat.setWidgetState("main", "w_a", { b: 2 })
    expect(chat.messagesByTab.main[0].state).toMatchObject({ a: 1, b: 2 })
    expect(sent.filter((f) => f.type === "widget_state")).toHaveLength(0)
    vi.advanceTimersByTime(499)
    expect(sent.filter((f) => f.type === "widget_state")).toHaveLength(0)
    vi.advanceTimersByTime(1)
    const states = sent.filter((f) => f.type === "widget_state")
    expect(states).toEqual([
      expect.objectContaining({ target: "main", event_id: "w_a", state: { a: 1, b: 2 } }),
    ])
  })

  it("keeps a state the history cannot hold yet, until the server has a newer one", () => {
    vi.useFakeTimers()
    const { chat, sent } = store()
    chat._onMessage(appFrame)
    const state = () => chat.messagesByTab.main[0].state
    const reread = () =>
      chat._setMessages("main", [{ ...chat.messagesByTab.main[0], state: { turn: "x" } }])
    const said = (frame) => chat._onMessage({ source: "main", event_id: "w_a", ...frame })
    chat.setWidgetState("main", "w_a", { n: 1 })
    reread()
    expect(state()).toEqual({ turn: "x", n: 1 })
    said({ type: "widget_state", state: { turn: "o" } })
    expect(state()).toEqual({ turn: "o", n: 1 })
    vi.advanceTimersByTime(600)
    reread()
    expect(state()).toEqual({ turn: "x", n: 1 })
    said({ type: "widget_state", state: { turn: "x", n: 7 } })
    reread()
    expect(state()).toEqual({ turn: "x" })

    chat.setWidgetState("main", "w_a", { n: 2 })
    vi.advanceTimersByTime(600)
    said({ type: "widget", update_target: "w_a", payload: { state: { n: 0 } } })
    expect(state().n).toBe(0)
    reread()
    expect(state()).toEqual({ turn: "x" })

    chat.setWidgetState("main", "w_a", { n: 3 })
    vi.advanceTimersByTime(600)
    said({ type: "widget_ack", kind: "state", status: "dropped" })
    reread()
    expect(state()).toEqual({ turn: "x" })

    chat.setWidgetState("main", "w_a", { n: 4 })
    vi.advanceTimersByTime(600)
    said({ type: "widget_ack", kind: "state", status: "accepted", confirm: sent.at(-1).confirm })
    reread()
    expect(state()).toEqual({ turn: "x", n: 4 })
    vi.advanceTimersByTime(6000)
    reread()
    expect(state()).toEqual({ turn: "x" })
  })

  it("keeps what was said to a question while the history was read", () => {
    const { chat } = store()
    const spec = { question_id: "q_1a2b3c", number: 1, prompt: "Merge?" }
    const at = { source: "main", event_id: "q_1a2b3c-1" }
    chat._onMessage({ ...legacyConfirm, ...at, payload: { ...legacyConfirm.payload, spec } })
    const read = (more) => {
      const [{ payload, ...row }] = chat.messagesByTab.main
      const { done: _d, said: _s, ...asked } = payload
      return [{ ...row, payload: { ...asked, ...more } }]
    }
    const early = read()
    const [ruby, onyx] = ["Ruby", "Onyx"].map((by) => ({ by, text: "Fine by me" }))
    chat._onMessage({ ...at, type: "widget_state", state: { said: [ruby], done: [0] } })
    chat._setMessages("main", early)
    expect(chat.messagesByTab.main[0].payload).toMatchObject({ said: [ruby], done: [0] })
    chat._setMessages("main", read({ said: [ruby, onyx], done: [0] }))
    expect(chat.messagesByTab.main[0].payload.said).toEqual([ruby, onyx])
  })

  it("sends a state again over a new connection until the server has written it", () => {
    vi.useFakeTimers()
    const { chat, sent } = store()
    chat._onMessage(appFrame)
    const states = () => sent.filter((f) => f.type === "widget_state").map((f) => f.state)
    chat.setWidgetState("main", "w_a", { n: 1 })
    vi.advanceTimersByTime(600)
    const first = sent.at(-1).confirm
    chat.setWidgetState("main", "w_a", { page: 2 })
    window.dispatchEvent(new Event("pagehide"))
    expect(states()).toEqual([{ n: 1 }, { n: 1, page: 2 }])
    const written = (confirm) =>
      chat._onMessage({
        type: "widget_ack",
        source: "main",
        event_id: "w_a",
        kind: "state",
        status: "accepted",
        confirm,
      })
    written(first)
    vi.advanceTimersByTime(60_000)
    chat._sendStatesAgain()
    expect(states().at(-1)).toEqual({ n: 1, page: 2 })
    written(sent.at(-1).confirm)
    chat._sendStatesAgain()
    expect(states()).toHaveLength(3)
  })
})

describe("chat store: client_hello", () => {
  function installFakeWebSocket() {
    const sockets = []
    class FakeWebSocket {
      static CONNECTING = 0
      static OPEN = 1
      static CLOSING = 2
      static CLOSED = 3
      constructor(url) {
        this.url = url
        this.readyState = FakeWebSocket.CONNECTING
        this.sent = []
        this.send = (raw) => this.sent.push(JSON.parse(raw))
        this.close = vi.fn()
        sockets.push(this)
      }
    }
    vi.stubGlobal("WebSocket", FakeWebSocket)
    return sockets
  }

  it("announces renderers on open before onOpen runs, then again on registry change", async () => {
    vi.useFakeTimers()
    const sockets = installFakeWebSocket()
    const chat = useChatStore()
    const order = []
    chat._openWs({
      generation: chat._instanceGeneration,
      url: "ws://x",
      onOpen: () => order.push("onOpen"),
      reconnect: vi.fn(),
    })
    const ws = sockets[0]
    const originalSend = ws.send
    ws.send = (raw) => {
      order.push(JSON.parse(raw).type)
      originalSend(raw)
    }
    ws.readyState = 1
    ws.onopen()
    expect(order).toEqual(["client_hello", "onOpen"])
    const hello = ws.sent[0]
    expect(hello).toMatchObject({ type: "client_hello", protocol: 1 })
    expect(Object.keys(hello.renderers).some((id) => id.startsWith("kt.card"))).toBe(false)

    registerWidgetRenderer("test.board", { render: () => null }, { version: 2 })
    await Promise.resolve()
    vi.advanceTimersByTime(299)
    expect(ws.sent.filter((f) => f.type === "client_hello")).toHaveLength(1)
    vi.advanceTimersByTime(1)
    const hellos = ws.sent.filter((f) => f.type === "client_hello")
    expect(hellos).toHaveLength(2)
    expect(hellos[1].renderers["test.board"]).toBe(2)
    unregisterWidgetRenderer("test.board")
    chat._helloWatchStop?.()
  })
})

describe("history replay: old and new widget rows", () => {
  it("rebuilds old UI events and new widget rows in order", () => {
    const events = [
      {
        type: "card",
        ui_event_id: "card_old",
        interactive: true,
        payload: { title: "Old card", actions: [{ id: "ok" }] },
      },
      { type: "ui_supersede", ui_event_id: "card_old" },
      {
        type: "widget",
        widget_id: "w_conf",
        renderer: "kt.confirm",
        version: 1,
        surface: "chat",
        interactive: true,
        title: "",
        spec: { prompt: "Proceed?", options: [{ id: "yes" }] },
        state: {},
        fallback: "Proceed?",
        routing: "drop",
      },
      {
        type: "widget_message",
        widget_id: "w_conf",
        name: "yes",
        data: {},
        origin: "renderer",
        routed_to: "waiter",
      },
      { type: "widget_close", widget_id: "w_conf" },
      {
        type: "widget",
        widget_id: "w_gen",
        renderer: "pkg.board",
        version: 1,
        surface: "chat",
        interactive: true,
        title: "Board",
        spec: { cells: 9 },
        state: { turn: "x" },
        fallback: "Board",
        routing: "agent",
      },
      {
        type: "widget_update",
        widget_id: "w_gen",
        patch: { state: { score: 1 }, title: "Board v2" },
      },
      { type: "widget_state", widget_id: "w_gen", state: { turn: "o", score: 1 } },
      { type: "widget_close", widget_id: "w_gen" },
    ]
    const { messages } = _replayEvents([], events, null, "main")
    const [oldCard, confirm, generic] = messages
    expect(oldCard).toMatchObject({ role: "ui_event", uiEventType: "card", superseded: true })
    expect(confirm).toMatchObject({
      role: "ui_event",
      uiEventType: "confirm",
      eventId: "w_conf",
      replied: true,
      repliedActionId: "yes",
      superseded: false,
    })
    expect(generic).toMatchObject({
      role: "widget",
      eventId: "w_gen",
      title: "Board v2",
      closed: true,
    })
    expect(generic.state).toEqual({ turn: "o", score: 1 })
  })

  it("one message when a legacy event is recorded in both the old and the widget shape", () => {
    const events = [
      { type: "confirm", ui_event_id: "w_dup", interactive: true, payload: { prompt: "Go?" } },
      {
        type: "widget",
        widget_id: "w_dup",
        renderer: "kt.confirm",
        interactive: true,
        spec: { prompt: "Go?" },
      },
      { type: "widget_message", widget_id: "w_dup", name: "yes", data: {} },
    ]
    const { messages } = _replayEvents([], events, null, "main")
    expect(messages).toHaveLength(1)
    expect(messages[0]).toMatchObject({
      role: "ui_event",
      replied: true,
      repliedActionId: "yes",
      viaWidget: true,
    })
  })

  const promptRow = (renderer, spec) => ({
    type: "widget",
    widget_id: "w_p",
    renderer,
    interactive: true,
    spec,
  })

  it.each([
    ["kt.confirm", { action_id: "allow_once" }, "allow_once", null],
    [
      "kt.ask_text",
      { action_id: "submit", values: { text: "eu-west" } },
      "submit",
      { text: "eu-west" },
    ],
  ])("keeps the answer the user gave to %s", (renderer, answer, actionId, values) => {
    const { messages } = _replayEvents(
      [],
      [
        promptRow(renderer, { prompt: "?" }),
        { type: "widget_close", widget_id: "w_p", reason: "replied", ...answer },
      ],
      null,
      "main",
    )
    expect(messages[0]).toMatchObject({
      replied: true,
      superseded: false,
      repliedActionId: actionId,
      repliedValues: values,
    })
  })

  it.each([
    ["timeout", { timedOut: true, superseded: false, cancelled: false }],
    ["cancelled", { timedOut: false, superseded: false, cancelled: true }],
    // Sessions recorded before "cancelled" had a name of its own.
    ["superseded", { timedOut: false, superseded: false, cancelled: true }],
  ])("does not call a prompt closed by %s answered", (reason, flags) => {
    const { messages } = _replayEvents(
      [],
      [
        promptRow("kt.confirm", { prompt: "?" }),
        { type: "widget_close", widget_id: "w_p", reason },
      ],
      null,
      "main",
    )
    expect(messages[0]).toMatchObject({ replied: false, repliedActionId: "", ...flags })
  })

  it("a question of an ended process stays closed, also on a branch that repeats it", () => {
    const row = { ...promptRow("kt.ask_text", { prompt: "?" }), event_id: 1 }
    const close = { type: "widget_close", widget_id: "w_p", reason: "cancelled", event_id: 2 }
    const at = (evt, branch, id) => ({ ...evt, event_id: id, turn_index: 1, branch_id: branch })
    const events = [at(row, 1, 1), close, { ...at(row, 2, 3), carried: true }]
    for (const branch of [1, 2]) {
      const { messages } = _replayEvents([], events, { 1: branch }, "main")
      expect(messages).toHaveLength(1)
      expect(messages[0].cancelled).toBe(true)
      expect(isOpenQuestion(messages[0])).toBe(false)
    }
  })

  it("a close also ends a question recorded before questions were widgets", () => {
    const { messages } = _replayEvents(
      [],
      [
        { type: "ask_text", ui_event_id: "old", interactive: true, payload: { prompt: "?" } },
        { type: "widget_close", widget_id: "old", reason: "cancelled" },
      ],
      null,
      "main",
    )
    expect(messages[0].cancelled).toBe(true)
  })

  it("ignores rows for widgets it never saw opened", () => {
    const { messages } = _replayEvents(
      [],
      [{ type: "widget_state", widget_id: "w_x", state: { a: 1 } }],
      null,
      "main",
    )
    expect(messages).toHaveLength(0)
  })
})

describe("chat store: widget hooks and input ownership", () => {
  const hooks = { onOpen: vi.fn(), onClose: vi.fn() }
  const frame = {
    type: "widget",
    source: "main",
    event_id: "w_h",
    surface: "chat",
    interactive: false,
    payload: { renderer: "test.hooked", version: 1, spec: { op: "list" }, routing: "drop" },
  }

  beforeEach(() => {
    hooks.onOpen = vi.fn()
    hooks.onClose = vi.fn()
    registerWidgetRenderer("test.hooked", { render: () => null }, hooks)
  })
  afterEach(() => unregisterWidgetRenderer("test.hooked"))

  it("calls onOpen once for a live open with the widget, store and tab", () => {
    const { chat } = store()
    chat._onMessage(frame)
    chat._onMessage(frame)
    chat._onMessage({ ...frame, update_target: "w_h", payload: { state: { a: 1 } } })
    expect(hooks.onOpen).toHaveBeenCalledTimes(1)
    const [ctx] = hooks.onOpen.mock.calls[0]
    expect(ctx.store).toBe(chat)
    expect(ctx.tab).toBe("main")
    expect(ctx.widget).toMatchObject({ id: "w_h", renderer: "test.hooked", spec: { op: "list" } })
  })

  it("calls onClose once when the open widget closes, never for an unknown one", () => {
    const { chat } = store()
    chat._onMessage({ type: "widget_close", source: "main", event_id: "w_h" })
    expect(hooks.onClose).not.toHaveBeenCalled()
    chat._onMessage(frame)
    chat._onMessage({ type: "widget_close", source: "main", event_id: "w_h" })
    chat._onMessage({ type: "widget_close", source: "main", event_id: "w_h" })
    expect(hooks.onClose).toHaveBeenCalledTimes(1)
    expect(hooks.onClose.mock.calls[0][0]).toMatchObject({ tab: "main", store: chat })
    expect(hooks.onClose.mock.calls[0][0].widget).toMatchObject({ id: "w_h", closed: true })
  })

  it("does not call hooks for replayed or history frames, or for other renderers", () => {
    const { chat } = store()
    chat._onMessage({ ...frame, event_id: "w_r", replay: true })
    chat._onMessage({ ...frame, event_id: "w_y", history: true })
    chat._onMessage({ type: "widget_close", source: "main", event_id: "w_r", replay: true })
    chat._onMessage({ ...frame, event_id: "w_o", payload: { ...frame.payload, renderer: "x.y" } })
    expect(chat.messagesByTab.main).toHaveLength(3)
    expect(hooks.onOpen).not.toHaveBeenCalled()
    expect(hooks.onClose).not.toHaveBeenCalled()
  })

  it("history replay of a recorded widget calls no hook", () => {
    const { messages } = _replayEvents(
      [],
      [
        { type: "widget", widget_id: "w_old", renderer: "test.hooked", spec: { op: "list" } },
        { type: "widget_close", widget_id: "w_old" },
      ],
      null,
      "main",
    )
    expect(messages).toHaveLength(1)
    expect(hooks.onOpen).not.toHaveBeenCalled()
    expect(hooks.onClose).not.toHaveBeenCalled()
  })

  it("owns exactly the inputs it sent, bounded, and a new store owns none", async () => {
    const { chat, sent } = store()
    chat.activeTab = "main"
    expect(chat.ownsInput(["c_1"])).toBe(false)
    await chat.send("hello")
    const id = sent.find((f) => f.type === "input").event_id
    expect(chat.ownsInput([id])).toBe(true)
    expect(chat.ownsInput(["c_other", id])).toBe(true)
    expect(chat.ownsInput(["c_other"])).toBe(false)
    expect(chat.ownsInput([])).toBe(false)
    expect(chat.ownsInput("not-a-list")).toBe(false)
    expect(chat.ownsInput(null)).toBe(false)
    expect(useChatStore("elsewhere").ownsInput([id])).toBe(false)

    for (let i = 0; i < 200; i++) {
      chat.processingByTab.main = false
      await chat.send(`m${i}`)
    }
    expect(chat.ownsInput([id])).toBe(false)
    const last = sent.filter((f) => f.type === "input").at(-1).event_id
    expect(chat.ownsInput([last])).toBe(true)

    setActivePinia(createPinia())
    expect(useChatStore().ownsInput([last])).toBe(false)
  })
})

describe("chat store: live widget table", () => {
  const hooks = { onOpen: vi.fn(), onClose: vi.fn(), onAck: vi.fn() }
  const open = (id = "w_t") => ({
    type: "widget",
    source: "main",
    event_id: id,
    surface: "chat",
    interactive: true,
    payload: { renderer: "test.live", version: 1, spec: { n: 1 }, routing: "drop" },
  })
  const close = (id = "w_t", reason = "timeout") => ({
    type: "widget_close",
    source: "main",
    event_id: id,
    payload: { reason },
  })
  const ack = (status, id = "w_t") => ({
    type: "widget_ack",
    source: "main",
    event_id: id,
    kind: "message",
    status,
  })

  function fakeSockets() {
    const sockets = []
    class FakeWebSocket {
      static OPEN = 1
      constructor(url) {
        this.url = url
        this.readyState = 0
        this.sent = []
        this.send = (raw) => this.sent.push(JSON.parse(raw))
        this.close = vi.fn()
        sockets.push(this)
      }
    }
    vi.stubGlobal("WebSocket", FakeWebSocket)
    return sockets
  }

  function connected(chat, autoReconnect) {
    const sockets = fakeSockets()
    chat._ws = null
    chat._openWs({
      generation: chat._instanceGeneration,
      url: "ws://x",
      onOpen: () => chat._flushWsBuffer(chat._instanceGeneration),
      reconnect: vi.fn(),
      autoReconnect,
    })
    const ws = sockets[0]
    ws.readyState = 1
    ws.onopen()
    return ws
  }

  beforeEach(() => {
    hooks.onOpen = vi.fn()
    hooks.onClose = vi.fn()
    hooks.onAck = vi.fn()
    registerWidgetRenderer("test.live", { render: () => null }, hooks)
  })
  afterEach(() => {
    unregisterWidgetRenderer("test.live")
    vi.unstubAllGlobals()
  })

  it("runs onOpen for a live open frame even when history already drew the row", () => {
    const { chat } = store()
    chat.messagesByTab.main = _replayEvents(
      [],
      [{ type: "widget", widget_id: "w_t", renderer: "test.live", spec: { n: 1 } }],
      null,
      "main",
    ).messages
    chat._onMessage(open())
    chat._onMessage(open())
    expect(chat.messagesByTab.main).toHaveLength(1)
    expect(hooks.onOpen).toHaveBeenCalledTimes(1)
    expect(hooks.onOpen.mock.calls[0][0].widget).toMatchObject({ id: "w_t", spec: { n: 1 } })
  })

  it("runs onClose for a live close whose row a history rebuild dropped", () => {
    const { chat } = store()
    chat._onMessage(open())
    chat.messagesByTab.main = []
    chat._onMessage(close())
    chat._onMessage(close())
    expect(hooks.onClose).toHaveBeenCalledTimes(1)
    const [ctx] = hooks.onClose.mock.calls[0]
    expect(ctx).toMatchObject({ tab: "main", store: chat, reason: "timeout" })
    expect(ctx.widget).toMatchObject({ id: "w_t", renderer: "test.live", closed: true })
  })

  it("a close for a widget that never opened live runs no onClose", () => {
    const { chat } = store()
    chat.messagesByTab.main = _replayEvents(
      [],
      [{ type: "widget", widget_id: "w_t", renderer: "test.live", spec: {} }],
      null,
      "main",
    ).messages
    chat._onMessage(close())
    expect(hooks.onClose).not.toHaveBeenCalled()
    expect(chat.messagesByTab.main[0].closed).toBe(true)
  })

  it("runs onAck for every live ack of a hooked widget, including one after its close", () => {
    const { chat } = store()
    chat._onMessage(ack("accepted"))
    chat._onMessage(open())
    chat._onMessage(ack("dropped"))
    chat._onMessage({ ...ack("accepted"), kind: "state" })
    chat._onMessage(close())
    chat._onMessage(ack("accepted"))
    chat._onMessage({ ...ack("accepted"), replay: true })
    expect(hooks.onAck.mock.calls.map(([c]) => [c.status, c.kind])).toEqual([
      ["dropped", "message"],
      ["accepted", "state"],
      ["accepted", "message"],
    ])
    const [ctx] = hooks.onAck.mock.calls[0]
    expect(ctx).toMatchObject({ tab: "main", store: chat })
    expect(ctx.widget).toMatchObject({ id: "w_t", renderer: "test.live" })
  })

  it("closing the socket for good closes every live widget with reason disconnected", () => {
    const { chat } = store()
    const ws = connected(chat, false)
    chat._onMessage(open("w_1"))
    chat._onMessage(open("w_2"))
    chat._onMessage(close("w_2"))
    ws.onclose()
    expect(chat.wsStatus).toBe("closed")
    expect(hooks.onClose.mock.calls.map(([c]) => [c.widget.id, c.reason])).toEqual([
      ["w_2", "timeout"],
      ["w_1", "disconnected"],
    ])
    chat._onMessage(close("w_1"))
    expect(hooks.onClose).toHaveBeenCalledTimes(2)
  })

  it("a transient reconnect keeps live widgets; giving up on it closes them", () => {
    vi.useFakeTimers()
    const { chat } = store()
    const ws = connected(chat, true)
    chat._onMessage(open("w_1"))
    ws.onclose()
    expect(chat.wsStatus).toBe("reconnecting")
    expect(hooks.onClose).not.toHaveBeenCalled()
    chat._instanceHostId = "another-host"
    vi.advanceTimersByTime(600)
    expect(chat.wsStatus).toBe("closed")
    expect(hooks.onClose.mock.calls.map(([c]) => c.reason)).toEqual(["disconnected"])
  })

  it("unbinding the store closes live widgets and forgets sent inputs", async () => {
    const { chat, sent } = store()
    chat.activeTab = "main"
    chat._onMessage(open("w_1"))
    await chat.send("hi")
    const id = sent.find((f) => f.type === "input").event_id
    chat.unbindFromInstance()
    expect(hooks.onClose.mock.calls.map(([c]) => [c.widget.id, c.reason])).toEqual([
      ["w_1", "disconnected"],
    ])
    expect(chat.ownsInput([id])).toBe(false)
  })

  it("sent inputs survive a transient reconnect and a same-instance init, not a rebind", async () => {
    vi.useFakeTimers()
    fakeSockets()
    const chat = useChatStore("scope_a")
    const instance = { id: "g1", type: "creature", creatures: [{ name: "main" }] }
    chat.initForInstance(instance)
    const ws = chat._ws
    ws.readyState = 1
    ws.onopen()
    chat.activeTab = "main"
    await chat.send("hi")
    const id = ws.sent.find((f) => f.type === "input").event_id
    ws.onclose()
    expect(chat.ownsInput([id])).toBe(true)
    vi.advanceTimersByTime(600)
    const again = chat._ws
    again.readyState = 1
    again.onopen()
    expect(chat.ownsInput([id])).toBe(true)
    chat.initForInstance(instance)
    expect(chat.ownsInput([id])).toBe(true)
    chat.initForInstance({ ...instance, id: "g2" })
    expect(chat.ownsInput([id])).toBe(false)
  })
})

describe("chat store: creatureForTab", () => {
  it("maps the root alias to the privileged creature and leaves other tabs alone", () => {
    const chat = useChatStore()
    expect(chat.creatureForTab("root")).toBe("root")
    chat._rootSourceName = "alice"
    expect(chat.creatureForTab("root")).toBe("alice")
    expect(chat.creatureForTab("bob")).toBe("bob")
    expect(chat.creatureForTab("ch:team")).toBe("ch:team")
  })
})
