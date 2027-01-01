/** Messages that wait for a running turn: held, changed, taken back, taken into the turn. */

import { describe, expect, it, vi } from "vitest"

import { terrariumAPI } from "@/platform/api/api"
import { useNotificationsStore } from "@/state/attention/notifications"
import { answerHistory, listen, openChat, roles, useFreshChat, words } from "../openChat"

useFreshChat()

const at = { turn_index: 1, branch_id: 1 }

/** A chat with a turn under way, and messages written meanwhile. */
async function busy(...lines) {
  const chat = openChat({ processingByTab: { main: true } })
  const sent = listen(chat)
  for (const line of lines) await chat.send(line)
  const queue = () => chat.queuedMessagesByTab.main
  return { chat, sent, queue, ids: queue()?.map((row) => row.eventId) }
}
const frame = (chat, type, more = {}) => chat._onMessage({ type, source: "main", ...more })
const injected = (chat, content, more = {}) =>
  frame(chat, "activity", { activity_type: "user_input_injected", content, ...at, ...more })

describe("a queued message", () => {
  it("waits on its own tab only, and can be changed there", async () => {
    const { chat, sent, queue, ids } = await busy("first")
    chat.tabs.push("bob")
    expect(sent[0]).toMatchObject({ type: "input", event_id: ids[0] })
    expect(ids[0]).toBeTruthy()
    expect(chat.messagesByTab.main).toEqual([])
    expect(chat.activeQueuedMessages).toHaveLength(1)
    chat.activeTab = "bob"
    expect(chat.activeQueuedMessages).toHaveLength(0)

    chat.editQueuedMessage("main", ids[0], "edited")
    expect(words(queue())).toEqual(["edited"])
    expect(sent[1]).toEqual({
      ...{ type: "input_edit", target: "main", event_id: ids[0] },
      content: [{ type: "text", text: "edited" }],
    })
  })

  it("stays after an edit that came in time, and goes after one that was too late", async () => {
    const { chat, queue, ids } = await busy("a", "b")
    frame(chat, "input_edit_ack", { event_id: ids[0], status: "edited" })
    frame(chat, "input_edit_ack", { event_id: ids[1], status: "already_sent" })
    expect(words(queue())).toEqual(["a"])
  })

  it.each([
    ["in time", "cancelled", false, true],
    ["too late", "already_sent", false, false],
    ["when its row is gone already", "cancelled", true, true],
  ])("is taken back %s", async (_when, status, gone, taken) => {
    const { chat, sent, queue, ids } = await busy("no")
    const [event_id] = ids
    const done = chat.cancelQueuedMessage("main", event_id)
    expect(sent[1]).toEqual({ type: "input_cancel", target: "main", event_id })
    expect(queue()[0].cancelling).toBe(true)
    if (gone) chat.queuedMessagesByTab.main = []
    frame(chat, "input_cancel_ack", { event_id, status })
    expect(await done).toBe(taken)
    expect(queue()).toEqual([])
  })

  it.each([
    ["sent now", "edited", true, 1],
    ["sent now, and a turn has it already", "already_sent", true, 0],
    ["left waiting while the turn is stopped", "edited", false, 1],
  ])("is changed first, then %s", async (_when, status, alone, stops) => {
    const { chat, ids } = await busy("old")
    const [event_id] = ids
    answerHistory([], { is_processing: false })
    const stop = vi.spyOn(terrariumAPI, "interruptCreature").mockResolvedValue({})
    chat.editQueuedMessage("main", event_id, "older")
    chat.editQueuedMessage("main", event_id, "new")
    const sent = chat.interrupt("main", { sendNow: alone ? event_id : "" })
    await Promise.resolve()
    expect(stop).not.toHaveBeenCalled()
    frame(chat, "input_edit_ack", { event_id, status })
    await sent
    expect(stop).toHaveBeenCalledTimes(stops)
  })

  it.each(["", "sent now"])("waits for an answer that is on its way %s", async (alone) => {
    const { chat, ids } = await busy("next")
    answerHistory([], { is_processing: false })
    const stop = vi.spyOn(terrariumAPI, "interruptCreature").mockResolvedValue({})
    const payload = { prompt: "Name?" }
    frame(chat, "ask_text", { event_id: "ev_1", interactive: true, payload })
    chat.submitUIReply("main", "ev_1", "submit", { text: "Old Tom" })
    const sent = chat.interrupt("main", { sendNow: alone && ids[0] })
    await Promise.resolve()
    expect(stop).not.toHaveBeenCalled()
    frame(chat, "ui_reply_ack", { event_id: "ev_1", status: "accepted" })
    await sent
    expect(stop).toHaveBeenCalledTimes(1)
  })

  it("stays while a silent machine keeps it waiting, and the user is told", async () => {
    const { chat, queue, ids } = await busy("hold")
    frame(chat, "input_waits", { event_id: ids[0], machine: "desk" })
    const notes = useNotificationsStore().toasts.map((note) => note.title)
    expect(notes).toEqual([expect.stringContaining("Not on desk yet")])
    expect(words(queue())).toEqual(["hold"])
  })
})

describe("a message that a running turn takes in", () => {
  it("leaves the queue for its place between the two parts of the answer", async () => {
    const { chat, queue } = await busy()
    const said = (content) => frame(chat, "text", { content, ...at })
    const job = { name: "bash", job_id: "j1", ...at }
    said("to-A")
    frame(chat, "activity", { activity_type: "tool_start", args: {}, ...job })
    await chat.send("B")
    await chat.send("C")
    frame(chat, "activity", { activity_type: "tool_done", output: "ok", ...job })
    const [row] = queue()
    injected(chat, [{ type: "text", text: "B" }])
    expect(words(queue())).toEqual(["C"])
    said("to-B")
    // Only the answer that is written now is drawn as one that grows.
    const grows = () => roles(chat.messagesByTab.main.filter((one) => one._streaming)).length
    expect([grows(), chat.messagesByTab.main[0]._streaming]).toEqual([1, false])
    // A trigger or a plugin gives plain text.
    injected(chat, "C")
    expect(queue()).toEqual([])
    const rows = chat.messagesByTab.main
    expect(roles(rows)).toEqual(["assistant", "user", "assistant", "user"])
    expect([rows[1].content, words([rows[2]])[0], rows[3].content]).toEqual(["B", "to-B", "C"])
    expect(rows[1]).toMatchObject({ id: row.id, injectedMidTurn: true })
    expect(rows[1].queued).toBeUndefined()
  })

  it("is shown when nobody wrote it here", async () => {
    const { chat } = await busy()
    injected(chat, "timer fired")
    expect(chat.messagesByTab.main).toMatchObject([
      { role: "user", content: "timer fired", injectedMidTurn: true },
    ])
  })
})

it("a message that goes alone leaves the others queued, until a turn takes them", () => {
  const row = (id) => ({
    id,
    eventId: id,
    role: "user",
    content: id,
    queued: true,
    backendQueued: true,
  })
  const chat = openChat({
    messagesByTab: { main: [{ id: "u1", role: "user", content: "A" }] },
    processingByTab: { main: true },
    queuedMessagesByTab: { main: ["B", "C", "D"].map(row) },
  })
  const waits = (...ids) => {
    const waiting = ids.map((id) => ({ id, kind: "user", preview: id, editable: true }))
    frame(chat, "activity", { activity_type: "event_queue", waiting })
  }
  const queued = () => words(chat.queuedMessagesByTab.main)
  const said = () => words(chat.messagesByTab.main.filter((one) => one.role === "user"))

  waits("C", "B", "D")
  frame(chat, "activity", { activity_type: "interrupt", goes_alone: "C" })
  expect(queued()).toEqual(["B", "D"])
  frame(chat, "processing_end")
  waits("B", "D")
  frame(chat, "processing_start")
  expect(queued()).toEqual(["B", "D"])
  expect(said()).toEqual(["A", "C"])
  frame(chat, "processing_end")
  waits()
  frame(chat, "processing_start")
  expect(queued()).toEqual([])
  expect(said()).toEqual(["A", "C", "B", "D"])
})
