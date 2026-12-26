import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { inboundOf } from "@/features/chat/store/inbound/inboundGroups"
import { waitingRows } from "@/features/chat/store/inbound/waitingEvents"

import { _replayEvents, useChatStore } from "@/features/chat/store/chat"

const frame = (activity_type, fields = {}) => ({
  type: "activity",
  source: "bob",
  activity_type,
  ...fields,
})
const direct = (text) => ({
  from: "alice",
  to: "bob",
  content_preview: text,
  with_content: true,
})
const waiting = (kind, id, preview, extra = {}) => ({
  id,
  kind,
  from: "",
  channel: "",
  preview,
  editable: kind === "user",
  ...extra,
})

/** What a reader sees, one line per row. */
const shape = (rows) =>
  rows.map((row) => {
    if (row.role === "assistant") return `text:${row.parts.map((p) => p.content || "").join("")}`
    if (row.role === "wire_inbound") return `from:${row.preview}`
    if (row.fromPage) return `page:${row.content}`
    if (row.role === "trigger") return `channel:${row.triggerContent}`
    if (row.role === "user") return `user:${row.content}`
    return row.role
  })

let chat
beforeEach(() => {
  setActivePinia(createPinia())
  chat = useChatStore()
  chat.messagesByTab = { bob: [] }
  chat.tabs = ["bob"]
})
const say = (content) => chat._onMessage({ type: "text", source: "bob", content })

const shown = () => waitingRows(chat.queuedMessagesByTab.bob, chat.waitingByTab.bob)

describe("chat store: events that wait for a creature", () => {
  it("keeps the running reply whole and lists what waits beside it", () => {
    say("<ui>half ")
    chat._onMessage(
      frame("event_queue", {
        waiting: [
          waiting("message", "e1", "look here", { from: "alice" }),
          waiting("channel", "e2", "team news", { from: "carol", channel: "team" }),
          waiting("job", "e3", "bash[1]"),
        ],
      }),
    )
    say("of a block</ui>")

    expect(shape(chat.messagesByTab.bob)).toEqual(["text:<ui>half of a block</ui>"])
    const rows = shown()
    expect(rows).toHaveLength(2)
    expect(rows[0].messages.map((m) => [m.from, m.channel, m.text])).toEqual([
      ["alice", "", "look here"],
      ["carol", "team", "team news"],
    ])
    expect([rows[1].kind, rows[1].preview]).toEqual(["job", "bash[1]"])
  })

  it("shows taken events between two replies, live as after a reload", () => {
    say("first round")
    chat._onMessage(frame("event_queue", { waiting: [waiting("message", "e1", "one")] }))
    chat._onMessage(frame("event_queue", { waiting: [] }))
    chat._onMessage(frame("wire_inbound", direct("one")))
    chat._onMessage(frame("trigger_fired", { channel: "team", sender: "carol", content: "two" }))
    chat._onMessage(frame("page_message", { page: "Trip · days", content: "3" }))
    say("second round")

    const order = [
      "text:first round",
      "from:one",
      "channel:two",
      "page:Trip · days",
      "text:second round",
    ]
    expect(shape(chat.messagesByTab.bob)).toEqual(order)
    expect(chat.messagesByTab.bob[0]._streaming).toBe(false)
    expect(shown()).toEqual([])

    const fired = { channel: "team", sender: "carol", content: "two" }
    const inbound = (content, activity, notice) => ({
      type: "inbound_message",
      content,
      notice: { activity, ...notice },
    })
    const logs = [
      [
        inbound("[direct from alice] one", "wire_inbound", direct("one")),
        inbound("[team] carol: two", "trigger_fired", fired),
        inbound("<widget_event/>", "page_message", { page: "Trip · days", content: "3" }),
      ],
      // Sessions of earlier versions.
      [
        { type: "activity:wire_inbound", ...direct("one") },
        { type: "trigger_fired", ...fired },
        // A tool that waited took this one.
        { type: "activity:page_message", page: "Trip · days", content: "3" },
      ],
    ]
    for (const taken of logs) {
      const { messages } = _replayEvents(
        [],
        [
          { type: "text_chunk", content: "first round", turn_index: 1, branch_id: 1 },
          ...taken,
          { type: "text_chunk", content: "second round", turn_index: 1, branch_id: 1 },
        ],
      )
      expect(shape(messages)).toEqual(order)
    }
  })

  it("shows what a user wrote into a channel, and which trigger fired without one", () => {
    const parts = [
      { type: "text", text: "hello **team**" },
      { type: "image_url", image_url: { url: "data:image/png;base64,AAAA" } },
    ]
    const fired = {
      channel: "team",
      sender: "human",
      content: parts,
      trigger_id: "channel_bob_team",
    }
    const timer = { trigger_id: "gem", content: "You wake up" }
    for (const notice of [fired, timer])
      chat._onMessage(frame("trigger_fired", { name: notice.trigger_id, ...notice }))
    const events = [fired, timer].map((notice) => ({
      type: "inbound_message",
      content: "as the model reads it",
      turn_index: 1,
      branch_id: 1,
      notice: { activity: "trigger_fired", ...notice },
    }))
    for (const rows of [chat.messagesByTab.bob, _replayEvents([], events).messages]) {
      expect(rows.map((row) => [row.content, row.triggerContent])).toEqual([
        ["channel: team from human", "hello **team** [image]"],
        ["gem", "You wake up"],
      ])
      expect(inboundOf(rows[0])).toMatchObject({ from: "human", text: "hello **team** [image]" })
    }
  })

  it("orders own queued messages among the rest and drops none that is not listed", () => {
    const own = (id) => ({ id: `u_${id}`, role: "user", content: id, eventId: id, queued: true })
    chat.queuedMessagesByTab = { bob: [own("c_1"), own("c_2")] }
    chat._onMessage(
      frame("event_queue", {
        waiting: [
          waiting("message", "e1", "before", { from: "alice" }),
          waiting("user", "c_1", "c_1"),
          waiting("trigger", "e2", "tick", { from: "clock" }),
        ],
      }),
    )
    expect(shown().map((row) => row.eventId || row.id)).toEqual(["e1", "c_1", "e2", "c_2"])
  })

  it("brings queued messages back after a reload and lets the taken one go", () => {
    chat._onMessage(
      frame("session_info", { waiting: [waiting("user", "c_9", "typed before the reload")] }),
    )
    const [row] = chat.queuedMessagesByTab.bob
    expect(row).toMatchObject({ eventId: "c_9", content: "typed before the reload" })

    chat._onMessage(frame("event_queue", { waiting: [] }))
    chat._onMessage(
      frame("user_input_injected", { content: "typed before the reload", pending_id: "c_9" }),
    )
    expect(chat.queuedMessagesByTab.bob).toEqual([])
    expect(shape(chat.messagesByTab.bob)).toEqual(["user:typed before the reload"])
  })

  it("adds no queued copy of a message the conversation already shows", () => {
    chat.messagesByTab.bob = [{ id: "u", role: "user", content: "hi", eventId: "c_1" }]
    chat._onMessage(frame("event_queue", { waiting: [waiting("user", "c_1", "hi")] }))
    expect(shown()).toEqual([])
  })

  it("ends the wait of a message that was taken while the page was away", () => {
    const own = (id) => ({ id: `u_${id}`, role: "user", content: id, eventId: id, queued: true })
    const said = (id) => ({ id: `h_${id}`, role: "user", content: id, eventId: id })
    chat.queuedMessagesByTab = { bob: [own("c_1"), own("c_2"), own("c_3")] }
    // The history that is read again holds one, and the next report finds another.
    chat._setMessages("bob", [said("c_1")])
    expect(shown().map((row) => row.eventId)).toEqual(["c_2", "c_3"])
    chat.messagesByTab.bob.push(said("c_2"))
    chat._onMessage(frame("session_info", { waiting: [] }))
    expect(shown().map((row) => row.eventId)).toEqual(["c_3"])
  })
})

describe("chat store: messages a restart left unsent", () => {
  const left = (extra = {}) =>
    chat._onMessage(
      frame("event_queue", {
        waiting: [waiting("user", "p1", "are you there", { editable: false, unsent: true })],
        ...extra,
      }),
    )

  it("stand in the queue through other turns until the user sends them", () => {
    left()
    expect(shown()).toMatchObject([{ content: "are you there", unsent: true, locked: true }])
    chat._onMessage({ type: "processing_start", source: "bob" })
    chat._onMessage(frame("interrupt"))
    chat._onMessage({ type: "processing_end", source: "bob" })
    expect(chat.messagesByTab.bob.filter((m) => m.role === "user")).toEqual([])
    expect(shown()).toHaveLength(1)

    const send = vi.fn()
    chat._ws = { readyState: WebSocket.OPEN, send }
    chat.sendUnsentMessage("bob", "p1")
    expect(JSON.parse(send.mock.calls[0][0])).toEqual({
      type: "input_send",
      target: "bob",
      event_id: "p1",
    })

    // The answer: it was said, and waits no more.
    chat.processingByTab.bob = false
    chat._onMessage({ type: "user_input", source: "bob", content: "are you there", event_id: "p1" })
    chat._onMessage(frame("event_queue", { waiting: [] }))
    expect(shown()).toEqual([])
    const said = chat.messagesByTab.bob.filter((m) => m.role === "user")
    expect(said.map((m) => m.content)).toEqual(["are you there"])
  })

  it("wait like any other once they are sent behind a running turn", () => {
    left()
    chat.processingByTab.bob = true
    chat._onMessage({ type: "user_input", source: "bob", content: "are you there", event_id: "p1" })
    chat._onMessage(frame("event_queue", { waiting: [waiting("user", "p1", "are you there")] }))
    expect(shown()).toHaveLength(1)
    expect(shown()[0].unsent).toBeFalsy()
  })
})
