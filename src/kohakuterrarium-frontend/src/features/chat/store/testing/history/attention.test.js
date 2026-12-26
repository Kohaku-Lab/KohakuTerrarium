/** What asks for the user: questions that wait, and turns that ended. */

import { beforeEach, describe, expect, it } from "vitest"

import { subscribeAttentionEdges } from "@/state/attention/attention"
import { answerHistory, holdHistory, openChat, useFreshChat } from "../openChat"

useFreshChat()

let chat
beforeEach(() => (chat = openChat()))
const frame = (type, more = {}) => chat._onMessage({ type, source: "main", ...more })
const question = { interactive: true, surface: "chat", payload: { prompt: "Deploy it?" } }
const asks = (event_id) => frame("ask_text", { event_id, ...question })
const stored = (event_id, ui_event_id) => ({ type: "ask_text", event_id, ui_event_id, ...question })
const waiting = () => [...chat.attentionByTab.main.pending]
const row = (id) => chat.messagesByTab.main.find((message) => message.eventId === id)

describe("a question and a record that was asked for before it", () => {
  it("stays when it came meanwhile", async () => {
    const read = holdHistory()
    const load = chat._resyncHistory("main")
    const answer = await read()
    asks("live")
    answer([])
    await expect(load).resolves.toBe(false)
    expect(waiting()).toEqual(["live"])
    expect(row("live")).toBeTruthy()
  })

  it("stays answered when it was answered meanwhile", async () => {
    asks("q1")
    const read = holdHistory()
    const load = chat._resyncHistory("main")
    const answer = await read()
    frame("ui_supersede", { event_id: "q1" })
    answer([stored(1, "q1")])
    await expect(load).resolves.toBe(false)
    expect(waiting()).toEqual([])
    expect(row("q1").superseded).toBe(true)
  })
})

it("the record brings back the questions that still wait, and counts no turn as new", async () => {
  frame("processing_start")
  frame("processing_end")
  answerHistory([
    ...[stored(1, "answered"), { type: "ui_supersede", event_id: 2, ui_event_id: "answered" }],
    ...[stored(3, "open"), { type: "processing_start", event_id: 4 }],
    { type: "processing_end", event_id: 5 },
  ])
  await chat._resyncHistory("main")
  expect(chat.attentionSummary("main")).toEqual({ pending: 1, completed: 1 })
  expect(waiting()).toEqual(["open"])
  expect(row("answered")).toMatchObject({ role: "ui_event", superseded: true })
  expect(row("open")).toMatchObject({
    role: "ui_event",
    tab: "main",
    superseded: false,
    replied: false,
  })
})

describe("the news of a chat says", () => {
  /** What is told of these frames: `[kind, summary]` each. */
  function told(send) {
    const edges = []
    const stop = subscribeAttentionEdges((edge) => edges.push(edge))
    send()
    stop()
    return edges.map((edge) => [edge.kind, edge.summary])
  }
  const runs = (at, ...texts) => {
    frame("processing_start", at)
    for (const content of texts) frame("text", { content, ...at })
    frame("processing_end", at)
  }

  it("what the turn that ended answered, and nothing of an earlier one", () => {
    const news = told(() => {
      runs({}, "Deploy finished. ", "All checks passed.")
      runs({})
    })
    expect(news).toEqual([
      ["completed", "Deploy finished. All checks passed."],
      ["completed", undefined],
    ])
  })

  it("the same of a turn on a branch that is not on the screen", () => {
    chat.branchViewByTab = { main: { 1: 1 } }
    const news = told(() => runs({ turn_index: 1, branch_id: 2 }, "Regenerated answer."))
    expect(news).toEqual([["completed", "Regenerated answer."]])
    expect(chat.messagesByTab.main).toEqual([])
  })

  it("what is asked", () => {
    expect(told(() => asks("q1"))).toEqual([["waiting-input", "Deploy it?"]])
  })
})
