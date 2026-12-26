/** Where the answer of a command stands among the rows of the chat. */

import { beforeEach, describe, expect, it } from "vitest"

import { answerHistory, holdHistory, openChat, turn, useFreshChat, words } from "../openChat"

useFreshChat()

let chat
beforeEach(() => (chat = openChat()))
const shown = () => words(chat.messagesByTab.main)
const answered = (context) =>
  chat.addCommandResult("main", "/goal list", { output: "Goals" }, context)

/** Draw the chat from these events; `view` is the branch chosen for a turn. */
function draw(events, view) {
  chat.eventsByTab.main = events
  if (view) chat.branchViewByTab.main = view
  chat._rebuildMessages("main")
}
const one = turn(1, "one")
const two = turn(2, "two", undefined, { turn_index: 2 })

it("stays between what was before and after it, however often the chat is drawn", () => {
  draw(one)
  answered()
  draw([...one, ...two])
  expect(shown()).toEqual(["one", "Goals", "two"])
  expect(chat.messagesByTab.main[1]).toMatchObject({
    role: "command_result",
    command: "/goal list",
  })
})

it("stays behind the last row that is left when the record gets shorter", () => {
  const plain = (event_id, content) => ({ type: "user_input", event_id, content })
  draw([plain(1, "one"), plain(2, "two"), plain(3, "three")])
  answered()
  draw([plain(1, "one")])
  draw([plain(1, "one"), plain(4, "after compact")])
  expect(shown()).toEqual(["one", "Goals", "after compact"])
})

it("stands before what was said while the command ran", () => {
  draw(one)
  const context = chat.captureCommandResultContext("main")
  chat.messagesByTab.main.push({ id: "later", role: "user", content: "after" })
  answered(context)
  expect(shown()).toEqual(["one", "Goals", "after"])
})

describe("with two branches", () => {
  const first = turn(1, "branch one", "reply")
  const second = turn(5, "branch two", undefined, { branch_id: 2 })

  it.each([
    ["before", false],
    ["after", true],
  ])("belongs to the one it was asked on, answered %s the switch", (_when, later) => {
    draw([...first, ...second], { 1: 1 })
    const context = later ? chat.captureCommandResultContext("main") : undefined
    if (!later) answered()
    draw(chat.eventsByTab.main, { 1: 2 })
    if (later) answered(context)
    expect(shown()).toEqual(["branch two"])
    draw(chat.eventsByTab.main, { 1: 1 })
    expect(shown()).toEqual(["branch one", "reply", "Goals"])
  })

  it("belongs to the one that the first record showed, when it was asked before that", () => {
    const context = chat.registerCommandResultContext("main")
    draw([...turn(1, "branch one"), ...second], {})
    draw(chat.eventsByTab.main, { 1: 1 })
    answered(context)
    expect(shown()).toEqual(["branch one"])
    draw(chat.eventsByTab.main, { 1: 2 })
    expect(shown()).toEqual(["branch two", "Goals"])
  })

  it("stands before the next message of its own branch, not of the other", () => {
    draw([...turn(1, "branch one"), ...second], { 1: 1 })
    const context = chat.registerCommandResultContext("main")
    const say = (content) =>
      chat._addMsg("main", { id: content, eventId: content, role: "user", content })
    draw(chat.eventsByTab.main, { 1: 2 })
    say("on the other")
    draw(chat.eventsByTab.main, { 1: 1 })
    say("on its own")
    answered(context)
    expect(shown()).toEqual(["branch one", "Goals", "on its own"])
  })
})

describe("while the history is still being read", () => {
  it("comes after what the record brings", async () => {
    const read = holdHistory()
    const load = chat._loadHistory("main")
    answered()
    const answer = await read()
    answer(turn(1, "older"))
    await expect(load).resolves.toBe(true)
    expect(shown()).toEqual(["older", "Goals"])
  })

  it("comes before a message that was sent meanwhile, and that record is not shown", async () => {
    const read = holdHistory()
    const load = chat._resyncHistory("main", { initialLoad: true })
    const answer = await read()
    const context = chat.registerCommandResultContext("main")
    chat._addMsg("main", { id: "later", eventId: "c_later", role: "user", content: "after" })
    answered(context)
    expect(shown()).toEqual(["Goals", "after"])
    answer(turn(1, "stale"))
    await expect(load).resolves.toBe(false)
    expect(shown()).toEqual(["Goals", "after"])
  })

  it("keeps its place before that message once the record knows it", async () => {
    const context = chat.registerCommandResultContext("main")
    answered(context)
    chat._addMsg("main", { id: "later", eventId: "c_later", role: "user", content: "after" })
    const [asked] = turn(3, "after", undefined, { turn_index: 2 })
    answerHistory([...turn(1, "older"), { ...asked, pending_id: "c_later" }])
    await expect(chat._resyncHistory("main")).resolves.toBe(true)
    expect(shown()).toEqual(["older", "Goals", "after"])
    expect(chat.messagesByTab.main[2].eventId).toBe("c_later")
  })

  it("is there again when the tab of a session without a record is opened again", async () => {
    answered()
    chat.messagesByTab.main = []
    answerHistory([])
    await expect(chat._resyncHistory("main", { initialLoad: true })).resolves.toBe(true)
    expect(shown()).toEqual(["Goals"])
  })
})
