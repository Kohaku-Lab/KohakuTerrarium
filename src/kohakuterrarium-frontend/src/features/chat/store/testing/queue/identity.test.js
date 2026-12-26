/** Which of the messages written here a message from KT is: by its id, else by all it holds. */

import { describe, expect, it, vi } from "vitest"

import { _replayEvents } from "@/features/chat/store/chat"
import { agentAPI } from "@/platform/api/api"
import { answerHistory, listen, openChat, turn, useFreshChat } from "../openChat"

useFreshChat()

const picture = (data, more = {}) => ({
  type: "image_url",
  image_url: { url: `data:image/png;base64,${data}`, detail: "low" },
  ...more,
})
const [A, B] = [picture("aaa"), picture("bbb")]
const said = (text) => ({ type: "text", text })
const users = (chat) => chat.messagesByTab.main.filter((row) => row.role === "user")

/** `written` are `[id, parts]`, `is` the one that the message from KT is; null for a new one. */
const CASES = [
  ["the one with its id, among two that say the same", [["c1", [said("x")]], ["c2", [said("x")]]], { pending_id: "c2", content: [said("x")] }, "c2"], // prettier-ignore
  ["the one with its id, with what KT made of it", [["c1", [said("x")]]], { pending_id: "c1", content: [said("x"), A] }, "c1"], // prettier-ignore
  ["a new one when nobody has its id, though it says the same", [["c1", [said("x"), A]]], { pending_id: "c9", content: [said("x"), B] }, null], // prettier-ignore
  ["a new one when the same picture was sent again", [["c1", [A]]], { pending_id: "c2", content: [A] }, null], // prettier-ignore
  ["without an id the only one that holds the same", [["c1", [said("x")]]], { content: [said("x")] }, "c1"], // prettier-ignore
  ["without an id a new one when two hold the same", [["c1", [said("x")]], ["c2", [said("x")]]], { content: [said("x")] }, null], // prettier-ignore
  ["without an id a new one when the picture is another", [["c1", [A]]], { content: [B] }, null],
  [
    "without an id a new one when only the name of the file is another",
    [["c1", [picture("aaa", { meta: { source_name: "a.png" } })]]],
    { content: [picture("aaa", { meta: { source_name: "b.png" } })] },
    null,
  ],
]

describe.each(["on the screen", "in the queue"])("a message from KT and those %s:", (where) => {
  it.each(CASES)("it is %s", (_which, written, message, is) => {
    const rows = written.map(([eventId, contentParts]) => ({
      ...{ id: `u_${eventId}`, eventId, role: "user", contentParts, _inputEchoPending: true },
      content: contentParts.map((part) => part.text ?? "").join(""),
    }))
    const queued = where === "in the queue"
    const chat = openChat({ queuedMessagesByTab: { main: queued ? rows : [] } })
    chat.messagesByTab.main = queued ? [] : rows
    const hear = () =>
      queued
        ? chat._handleUserInputInjected("main", message)
        : chat._handleUserInput("main", { event_id: 40, ...message })
    hear()
    const count = queued ? 1 : written.length + (is ? 0 : 1)
    expect(users(chat)).toHaveLength(count)
    const shown = is ? users(chat).find((row) => row.id === `u_${is}`) : users(chat).at(-1)
    expect(shown.contentParts).toEqual(message.content)
    if (!is) expect(written.map(([id]) => `u_${id}`)).not.toContain(shown.id)
    if (message.pending_id) expect(shown.eventId).toBe(message.pending_id)
    const left = written.map(([id]) => id).filter((id) => !(queued && id === is))
    if (queued) expect(chat.queuedMessagesByTab.main.map((row) => row.eventId)).toEqual(left)
    // Heard once more it changes nothing.
    if (is && message.pending_id) hear()
    expect(users(chat)).toHaveLength(count)
  })
})

it.each(["injection", "processing_start"])(
  "a queued picture that KT told of is there once after the %s",
  async (next) => {
    const chat = openChat({ processingByTab: { main: true } })
    listen(chat)
    await chat.send([A])
    const [{ eventId }] = chat.queuedMessagesByTab.main
    const echo = { content: [A], pending_id: eventId }
    chat._handleUserInput("main", echo)
    expect(users(chat)).toHaveLength(0)
    if (next === "injection") chat._handleUserInputInjected("main", echo)
    else chat._onMessage({ type: "processing_start", source: "main" })
    chat._handleUserInputInjected("main", echo)
    expect(chat.queuedMessagesByTab.main).toHaveLength(0)
    expect(users(chat)).toMatchObject([{ eventId }])
  },
)

it("a queued message that was changed is shown as it is now", async () => {
  const chat = openChat({ processingByTab: { main: true } })
  listen(chat)
  await chat.send([A])
  const [{ eventId }] = chat.queuedMessagesByTab.main
  chat._handleUserInput("main", { content: [A], pending_id: eventId })
  chat.editQueuedMessage("main", eventId, [B])
  chat._onMessage({ type: "processing_start", source: "main" })
  expect(users(chat)).toMatchObject([{ rawContent: [B], contentParts: [B] }])
})

describe("a message in the record", () => {
  const RAW = [A, { type: "vendor_part", value: "kept" }, said("caption")]
  function recorded(content) {
    const events = turn(1, content, "answer")
    const chat = openChat({ eventsByTab: { main: events } })
    chat.messagesByTab.main = _replayEvents([], events).messages
    return chat
  }

  it("is not taken for a new one that says the same", () => {
    const chat = recorded("same")
    chat._handleUserInput("main", { content: "same", event_id: 60 })
    expect(users(chat)).toHaveLength(2)
  })

  it("keeps all its parts in their order, also where they are written anew", async () => {
    const chat = recorded(RAW)
    expect(users(chat)[0].rawContent).toEqual(RAW)
    chat._handleUserInput("main", { content: RAW, pending_id: "new" })
    expect(users(chat).at(-1).rawContent).toEqual(RAW)
    chat.messagesByTab.main.pop()
    vi.spyOn(agentAPI, "regenerate").mockResolvedValue({ turn_index: 1, branch_id: 2 })
    answerHistory(chat.eventsByTab.main)
    await chat.regenerateLastResponse()
    const written = chat.eventsByTab.main.filter((event) => event._optimistic && event.content)
    expect(written.length).toBeGreaterThan(0)
    for (const event of written) expect(event.content).toEqual(RAW)
  })

  it.each([
    ["edit", "editMessage", [said("hello"), A]],
    ["regenerate", "regenerate", "hello"],
  ])("is there once after an %s, also when KT tells of it", async (kind, call, content) => {
    const chat = recorded("hello")
    vi.spyOn(agentAPI, call).mockResolvedValue({ turn_index: 1, branch_id: 2 })
    answerHistory(chat.eventsByTab.main)
    const pending =
      kind === "edit"
        ? chat.editMessage(0, content, { turnIndex: 1, latestBranch: 1, userPosition: 0 })
        : chat.regenerateLastResponse({ turnIndex: 1 })
    const { requestId } = chat.branchOperationByTab.main
    expect(requestId).toBeTruthy()
    const echo = { content, request_id: requestId, event_id: 80, turn_index: 1, branch_id: 2 }
    chat._handleUserInput("main", echo)
    expect(users(chat)).toHaveLength(1)
    if (kind === "edit") expect(users(chat)[0].contentParts).toEqual(content)
    await pending
  })
})
