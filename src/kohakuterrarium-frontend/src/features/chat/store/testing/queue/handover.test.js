/**
 * Stop with a message in the queue: the next turn takes it, and until then the chat is
 * shown as working, though the stopped turn ended.
 */

import { beforeEach, describe, expect, it, vi } from "vitest"

import { agentAPI, terrariumAPI } from "@/platform/api/api"
import { answerHistory, holdHistory, openChat, turn, useFreshChat, words } from "../openChat"

useFreshChat()

let chat
const frame = (type, more = {}) => chat._onMessage({ type, source: "main", ...more })
const begins = (turn_index = 2) => frame("processing_start", { turn_index, branch_id: 1 })
const ends = (turn_index = 1) => frame("processing_end", { turn_index, branch_id: 1 })
const stopped = () => frame("activity", { activity_type: "interrupt" })
const acked = (key, status) => frame("input_cancel_ack", { event_id: `c_${key}`, status })
const followUp = () => chat._queuedFollowUpByTab.main
const working = () => {
  // The composer and the transcript say the same.
  expect(Boolean(chat.processing && chat.viewingRunningBranch)).toBe(chat.processing)
  return chat.processing
}

/** A turn that writes, and messages in the queue; `confirmed` when KT said it has them. */
function writing(keys = ["a"], confirmed = true) {
  const row = (key) => ({
    ...{ id: `u_${key}`, eventId: `c_${key}`, role: "user", content: `q-${key}` },
    ...{ contentParts: [{ type: "text", text: `q-${key}` }], queued: true, queuedTab: "main" },
    ...(confirmed ? { backendQueued: true } : {}),
  })
  const partial = { type: "text", content: "partial", _streaming: true }
  chat = openChat({
    processingByTab: { main: true },
    _streamingBranchByTab: { main: { turnIndex: 1, branchId: 1 } },
    queuedMessagesByTab: { main: keys.map(row) },
    messagesByTab: {
      main: [
        { id: "u_0", role: "user", content: "first" },
        { id: "m_1", role: "assistant", parts: [partial], _streaming: true },
      ],
    },
  })
}
/** The same with the turn stopped and ended, so the next one is waited for. */
function held(keys) {
  writing(keys)
  stopped()
  ends()
  expect(working()).toBe(true)
  expect(followUp().holding).toBe(true)
}
function released() {
  expect(working()).toBe(false)
  expect(chat._queuedFollowUpByTab).toEqual({})
}

it("shows the chat as working from the stopped turn to the end of the next", async () => {
  writing(["a", "b"])
  const answer = holdHistory()
  let stop
  vi.spyOn(terrariumAPI, "interruptCreature").mockReturnValue(new Promise((yes) => (stop = yes)))
  const call = chat.interrupt("main")
  const injected = { activity_type: "user_input_injected", content: "q-b", pending_id: "c_b" }
  const steps = [
    stopped,
    ends,
    async () => {
      // What is read now does not know the next turn yet: nothing of it is shown.
      stop({ status: "interrupted" })
      const read = await answer()
      read(turn(1, "first"), { is_processing: true })
      await call
      expect(chat.eventsByTab.main || []).toEqual([])
    },
    () => frame("activity", { ...injected, turn_index: 2, branch_id: 1 }),
    begins,
  ]
  for (const step of steps) {
    await step()
    expect(working()).toBe(true)
    expect(chat.queuedMessagesByTab.main).toEqual([])
    expect(words(chat.messagesByTab.main).toSorted()).toEqual(["first", "partial", "q-a", "q-b"])
  }
  ends(2)
  released()
})

it.each([
  ["nothing", [], true],
  ["a message that KT did not confirm", ["a"], false],
])("ends with the stopped turn when the queue held %s", (_what, keys, confirmed) => {
  writing(keys, confirmed)
  stopped()
  expect(working()).toBe(true)
  expect(chat.queuedMessagesByTab.main).toEqual([])
  expect(words(chat.messagesByTab.main)).toHaveLength(2 + keys.length)
  ends()
  released()
})

describe("no longer waits for the next turn", () => {
  it.each([
    ["when the creature is idle", () => frame("idle")],
    ["after an error", () => frame("error", { content: "boom" })],
    ["when the last message was taken back", () => acked("a", "cancelled")],
  ])("%s", async (_when, happens) => {
    held()
    const read = answerHistory(turn(1, "first"))
    happens()
    released()
    // What the record says now is shown.
    await vi.waitFor(() => expect(read).toHaveBeenCalled())
  })

  it("when the message is taken back before the stopped turn has ended", () => {
    writing()
    stopped()
    acked("a", "cancelled")
    expect(working()).toBe(true)
    ends()
    released()
  })

  it("once it began, also when the end of the stopped one was never heard", () => {
    writing()
    stopped()
    begins()
    expect(working()).toBe(true)
    ends(2)
    released()
  })

  it("when the line broke, so the history of the next one is shown", async () => {
    held()
    const [onOpen, reconnect] = [vi.fn(), vi.fn()]
    const socket = {}
    vi.stubGlobal("WebSocket", function () {
      return Object.assign(socket, { close() {} })
    })
    chat._openWs({ generation: chat._instanceGeneration, url: "ws://x", onOpen, reconnect })
    socket.onclose()
    // The end of the stopped turn, heard again on the new line, begins no new wait.
    ends()
    released()
    answerHistory(turn(1, "first", "answer"), { is_processing: false })
    expect(await chat._loadHistory("main")).toBe(true)
    expect(words(chat.messagesByTab.main)).toEqual(["first", "answer"])
  })

  it("in another session", async () => {
    held()
    vi.spyOn(chat, "_connectTerrarium").mockImplementation(() => {})
    const other = { id: "g2", graph_id: "g2", session_id: "g2", type: "creature", channels: [] }
    chat.initForInstance({ ...other, creatures: [{ name: "main" }] }, { autoReconnect: false })
    expect(chat._queuedFollowUpByTab).toEqual({})
    answerHistory(turn(1, "another", "answer"), { is_processing: false })
    expect(await chat._loadHistory("main")).toBe(true)
    expect(words(chat.messagesByTab.main)).toEqual(["another", "answer"])
  })
})

it.each([
  ["one of two messages is taken back", ["a", "b"], "cancelled", ["c_b"]],
  ["taking it back came too late", ["a"], "already_sent", ["c_a"]],
])("waits on when %s", async (_what, keys, status, left) => {
  held(keys)
  acked("a", status)
  expect(working()).toBe(true)
  expect(followUp()).toEqual({ ids: left, holding: true })
  begins()
  expect(working()).toBe(true)
  // From here on the record is shown again.
  const next = turn(5, "q-a", "answer", { turn_index: 2, path: [[1, 1]] })
  answerHistory([...turn(1, "first"), ...next], { is_processing: true })
  expect(await chat._resyncHistory("main")).toBe(true)
  expect(words(chat.messagesByTab.main)).toEqual(["first", "q-a", "answer"])
})

describe("when the next turn never begins", () => {
  let running
  let read
  const record = () => ({ events: turn(1, "first"), is_processing: running })
  const wait = (ms) => vi.advanceTimersByTimeAsync(ms)
  beforeEach(() => {
    vi.useFakeTimers()
    vi.spyOn(console, "warn").mockImplementation(() => {})
    held()
    running = true
    read = vi.spyOn(terrariumAPI, "getHistory").mockImplementation(async () => record())
  })

  it("a second Stop ends the wait", async () => {
    vi.spyOn(terrariumAPI, "interruptCreature").mockImplementation(async () => {
      running = false
      return { status: "interrupted" }
    })
    await wait(400)
    expect(working()).toBe(true)
    // Each Stop also brings frames of hooks, which make the read that follows it old.
    read.mockImplementationOnce(async () => {
      frame("activity", { activity_type: "plugin_hook_timing", hook: "on_interrupt" })
      return record()
    })
    await chat.interrupt("main")
    await wait(400)
    released()
    expect(words(chat.messagesByTab.main)).toEqual(["first"])
  })

  it("the record ends it as soon as it says that the creature is idle, and is read no more", async () => {
    await wait(400)
    expect(read).toHaveBeenCalledTimes(1)
    expect(working()).toBe(true)
    expect(chat.eventsByTab.main || []).toEqual([])
    running = false
    await wait(2000)
    released()
    const reads = read.mock.calls.length
    await wait(20000)
    expect(read).toHaveBeenCalledTimes(reads)
  })

  it("a long wait asks now and then, until the turn begins", async () => {
    await wait(10000)
    expect(followUp()).toEqual({ ids: ["c_a"], holding: true })
    const reads = read.mock.calls.length
    expect(reads).toBeGreaterThanOrEqual(4)
    expect(reads).toBeLessThanOrEqual(6)
    begins()
    await wait(20000)
    expect(read).toHaveBeenCalledTimes(reads)
    expect(working()).toBe(true)
  })

  it("a creature that is gone ends it, a read that failed does not", async () => {
    const failed = (status) => Object.assign(new Error("failed"), { response: { status } })
    read.mockRejectedValueOnce(new Error("Network Error"))
    read.mockRejectedValueOnce(failed(500)).mockRejectedValue(failed(404))
    await wait(2400)
    expect(read).toHaveBeenCalledTimes(2)
    expect(working()).toBe(true)
    await wait(2000)
    released()
    await wait(20000)
    expect(read).toHaveBeenCalledTimes(3)
  })

  it("an edit that dropped the message and was refused ends it", async () => {
    vi.spyOn(agentAPI, "editMessage").mockImplementation(async () => {
      running = false
      throw Object.assign(new Error("refused"), { response: { status: 409, data: {} } })
    })
    const result = await chat.editMessage(0, "first edited", { turnIndex: 1, latestBranch: 1 })
    expect(result.ok).toBe(false)
    await wait(400)
    released()
  })

  it("the wait goes on under the new name of the creature", async () => {
    chat.tabs = ["lead", "main"]
    chat.retarget("main", "renamed")
    await wait(2500)
    expect(chat.processingByTab.renamed).toBe(true)
    expect(chat._queuedFollowUpByTab).toEqual({ renamed: { ids: ["c_a"], holding: true } })
    running = false
    await wait(2000)
    expect(chat.processingByTab.renamed).toBe(false)
    expect(chat._queuedFollowUpByTab).toEqual({})
  })
})

it("does not take the word of a record that was asked for before the wait", async () => {
  vi.useFakeTimers()
  writing()
  const answer = holdHistory()
  const early = chat._resyncHistory("main")
  const read = await answer()
  vi.advanceTimersByTime(50)
  stopped()
  ends()
  read(turn(1, "first"), { is_processing: false })
  expect(await early).toBe(false)
  expect(working()).toBe(true)
  expect(followUp()).toEqual({ ids: ["c_a"], holding: true })
})

it("Stop reaches the creature it was pressed for, and no other", async () => {
  chat = openChat({ tabs: ["ann", "bob"], activeTab: "ann" })
  chat.processingByTab = { ann: true, bob: true }
  answerHistory([], { is_processing: false })
  const stop = vi.spyOn(terrariumAPI, "interruptCreature").mockImplementation(async () => {
    chat._onMessage({ type: "processing_end", source: "bob" })
    return { status: "interrupted" }
  })
  await chat.interrupt("bob")
  expect(stop.mock.calls).toEqual([["g1", "bob", { sendNow: "" }]])
  expect(chat.processingByTab).toMatchObject({ ann: true, bob: false })
  await chat.interrupt("ann", { sendNow: "m1" })
  expect(stop).toHaveBeenLastCalledWith("g1", "ann", { sendNow: "m1" })
})
