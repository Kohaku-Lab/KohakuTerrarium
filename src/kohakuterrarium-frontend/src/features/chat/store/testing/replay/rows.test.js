/** Which rows the chat has, and in which order: live, drawn from the record, and both alike. */

import { describe, expect, it, vi } from "vitest"

import { _replayEvents } from "@/features/chat/store/chat"
import { answerHistory, openChat, roles, turn, useFreshChat, words } from "../openChat"

useFreshChat()

const drawn = (events, view) => words(_replayEvents([], events, view).messages)
const act = (chat, activity_type, fields) =>
  chat._handleActivity("main", { activity_type, ...fields })

describe("the rows of a record", () => {
  // Written while the turn ran, between the two parts of its answer.
  const old = turn(1, "A", "old-to-A").toSpliced(
    3,
    0,
    { ...turn(4, "B")[0], type: "user_input_injected" },
    { type: "text_chunk", event_id: 5, content: "old-to-B", turn_index: 1, branch_id: 1 },
  )
  const edited = turn(11, "A-edit", "new-to-A", { branch_id: 2 })
  it.each([
    ["in the order they were said", old, undefined, ["A", "old-to-A", "B", "old-to-B"]],
    [
      "of the newest branch, nothing of the other",
      [...old, ...edited],
      undefined,
      ["A-edit", "new-to-A"],
    ],
    [
      "of the branch that was chosen",
      [...old, ...edited],
      { 1: 1 },
      ["A", "old-to-A", "B", "old-to-B"],
    ],
    // The answer to an edit is on its way: the old branch must not flash up meanwhile.
    ["of a branch that is not there yet: none", old, { 1: 2 }, []],
    ["of a branch of which only the question is there", [...old, edited[0]], { 1: 2 }, ["A-edit"]],
  ])("are those %s", (_which, events, view, shown) => {
    expect(drawn(events, view)).toEqual(shown)
  })

  it("know which message of the user they are; one taken into a turn does not count", () => {
    const next = turn(21, "C", undefined, { turn_index: 2, path: [[1, 1]] })
    const { messages } = _replayEvents([], [...old, ...next])
    const users = messages.filter((row) => row.role === "user")
    expect(users.map((row) => [row.content, row.turnIndex, row.userPosition])).toEqual([
      ["A", 1, 0],
      ["B", 1, undefined],
      ["C", 2, 1],
    ])
  })

  it("join text of the old and the new kind", () => {
    const chunks = [
      { type: "text", content: "v1" },
      { type: "text_chunk", content: " then v2" },
    ]
    expect(drawn([{ type: "processing_start" }, ...chunks])).toEqual(["v1 then v2"])
  })

  it("keep their ids when an earlier part is summarised, and their objects when drawn again", () => {
    const events = [
      ...turn(1, "q1", "long answer"),
      ...turn(7, "q2", "a2", { turn_index: 2, path: [[1, 1]] }),
    ]
    const chat = openChat({ eventsByTab: { main: events } })
    chat._rebuildMessages("main")
    const before = [...chat.messagesByTab.main]
    const parts = before[3].parts[0]
    chat._rebuildMessages("main")
    chat.messagesByTab.main.forEach((row, i) => expect(row).toBe(before[i]))
    expect(chat.messagesByTab.main[3].parts[0]).toBe(parts)

    const summary = { type: "compact_replace", event_id: 11, round: 1, summary_text: "S" }
    const range = { replaced_from_event_id: 2, replaced_to_event_id: 4, messages_compacted: 2 }
    const { messages } = _replayEvents([], [...events, { ...summary, ...range }])
    expect(messages.some((row) => row.role === "compact")).toBe(true)
    expect(words(messages)).not.toContain("long answer")
    for (const kept of [before[2], before[3]])
      expect(messages.find((row) => row.id === kept.id)).toMatchObject({ role: kept.role })
  })
})

describe("a note about the session file", () => {
  it("stands between the turns, not inside an answer", () => {
    const note = { type: "file_note", event_id: 5, kind: "unreadable", entries: 2, file: "/s" }
    const next = turn(6, "two", undefined, { turn_index: 2 })
    const { messages } = _replayEvents([], [...turn(1, "one", "answer"), note, ...next])
    expect(roles(messages)).toEqual(["user", "assistant", "file_note", "user"])
    expect(messages[2].note).toMatchObject({ entries: 2, file: "/s" })
  })

  it("is there at once when a session could not be saved, until it is", () => {
    const chat = openChat({ messagesByTab: { main: [{ id: "m1", role: "assistant", parts: [] }] } })
    const note = { kind: "not_saved", error: "the disk is full" }
    act(chat, "file_note", { note })
    expect(chat.messagesByTab.main.at(-1)).toMatchObject({ role: "file_note", note })
    act(chat, "session_saved")
    expect(chat.messagesByTab.main.map((row) => row.id)).toEqual(["m1"])
  })
})

describe("what another machine did alone", () => {
  const asked = (event_id, content, turn_index, branch_id, ...path) => ({
    ...{ type: "user_message", event_id, content, turn_index, branch_id },
    parent_branch_path: path,
  })
  const note = { type: "file_note", kind: "away", machine: "bay", messages: 2, turn: 2 }
  const events = [
    asked(1, "both", 1, 1),
    asked(2, "here", 2, 1, [1, 1]),
    asked(3, "here too", 3, 1, [1, 1], [2, 1]),
    asked(4, "away", 2, 2, [1, 1]),
    { ...note, event_id: 5, here: 1, there: 2 },
    asked(6, "here again", 4, 1, [1, 1], [2, 1], [3, 1]),
  ]
  const said = (view, rows = events) =>
    _replayEvents([], rows, view).messages.map((m) => m.content || m.role)

  it("has its line where the two parted, on both branches", () => {
    const here = ["both", "file_note", "here", "here too", "here again"]
    expect(said({ 1: 1, 2: 1, 3: 1 })).toEqual(here)
    expect(said({ 1: 1, 2: 2 })).toEqual(["both", "file_note", "away"])
  })

  it("does not hide what was said here behind its summary", () => {
    const summary = {
      ...{ type: "compact_replace", event_id: 4.5, summary_text: "short", turn_index: 2 },
      ...{ branch_id: 2, parent_branch_path: [[1, 1]], replaced_from_event_id: 1 },
      replaced_to_event_id: 4,
      compact_path: [[1, 1], [2, 2]], // prettier-ignore
    }
    const rows = events.toSpliced(4, 0, summary)
    expect(said({ 1: 1, 2: 1 }, rows)).toContain("here too")
    expect(said({ 1: 1, 2: 2 }, rows)).toEqual(["compact", "file_note"])
  })

  it("is read as soon as the machine brings it", async () => {
    const chat = openChat({ activeTab: "other" })
    const brought = { kind: "away", machine: "bay", turn: 1, here: 1, there: 2 }
    const rows = [asked(1, "here", 1, 1), asked(2, "away", 1, 2)]
    answerHistory([...rows, { type: "file_note", event_id: 3, ...brought }], {
      branch_view: { 1: 1 },
    })
    act(chat, "file_note", { note: brought })
    await vi.waitFor(() => expect(chat.messagesByTab.main).toHaveLength(2))
    expect(chat.messagesByTab.main).toMatchObject([{ role: "file_note" }, { content: "here" }])
  })
})

it("says in place that the user stopped, live and after a reload, and nothing of another stop", () => {
  const chat = openChat({ messagesByTab: { main: [{ id: "u", role: "user", content: "go" }] } })
  act(chat, "interrupt")
  expect(chat.messagesByTab.main).toHaveLength(1)
  act(chat, "interrupt", { stopped_by: "user" })
  expect(roles(chat.messagesByTab.main)).toEqual(["user", "stopped"])

  const stop = (n, more) => ({
    type: "activity:interrupt",
    event_id: n + 0.5,
    turn_index: n,
    branch_id: 1,
    ...more,
  })
  const [first, second] = [1, 2].map((n) => turn(n, `q${n}`, undefined, { turn_index: n }))
  const events = [...first, stop(1, { stopped_by: "user" }), ...second, stop(2)]
  expect(roles(_replayEvents([], events).messages)).toEqual(["user", "stopped", "user"])
})

it("names the goal that began a turn, live and from both kinds of record", () => {
  const goal = { drive_id: "goal-abc", drive_kind: "goal", objective: "ship the release" }
  const chat = openChat({ messagesByTab: { main: [{ id: "m1", role: "assistant", parts: [] }] } })
  act(chat, "drive_turn", { delivery_reason: "resume", ...goal })
  const shown = {
    role: "trigger",
    content: "Drive: ship the release",
    triggerContent: goal.objective,
  }
  expect(chat.messagesByTab.main[1]).toMatchObject({ ...shown, driveId: "goal-abc" })
  for (const stored of [
    { type: "activity", activity_type: "drive_turn" },
    { type: "activity:drive_turn" },
  ]) {
    const rest = [{ type: "text", content: "working on it" }, { type: "processing_end" }]
    const events = [{ type: "processing_start" }, { ...stored, ...goal }, ...rest]
    // It stands right behind the shell of the turn.
    expect(_replayEvents([], events).messages[1]).toMatchObject(shown)
  }
})

describe("the messages of a channel", () => {
  const said = { channel: "team", sender: "a", content: "hi" }

  it("have their place, time and quote; a closed channel knows its first unread one", () => {
    const chat = openChat({ tabs: ["main", "ch:team"], messagesByTab: { main: [], "ch:team": [] } })
    const quote = { sender: "human", sender_id: "", text: "Who?" }
    const frame = { ...said, sender_id: "a_1", ts: 1766512646 }
    chat._handleChannelMessage({ ...frame, message_id: "m1", reply_to: "m0", quote })
    chat._handleChannelMessage({ ...frame, message_id: "m2" })
    expect(chat.messagesByTab["ch:team"][0]).toMatchObject({
      ...{ message_id: "m1", senderId: "a_1", replyTo: "m0", quote },
      timestamp: new Date(1766512646000).toISOString(),
    })
    expect(chat.unreadCounts["ch:team"]).toBe(2)
    expect(chat.firstUnreadByTab["ch:team"]).toBe("m1")
  })

  it("are marked once by each creature whose turn answered them", () => {
    const chat = openChat({ _rootSourceName: "ren" })
    chat.messagesByTab = { "ch:team": [], root: [], mika: [] }
    for (const message_id of ["m1", "m2"])
      chat._onMessage({ type: "channel_message", ...said, message_id })
    const done = { type: "activity", activity_type: "processing_complete", answered: ["m2"] }
    for (const source of ["root", "mika", "root"]) chat._onMessage({ ...done, source })
    const answered = chat.messagesByTab["ch:team"].map((row) => row.answeredBy)
    expect(answered).toEqual([[], ["ren", "mika"]])
  })

  it.each([true, false])(
    "are not there twice when a page and the line bring them (history=%s)",
    (history) => {
      const chat = openChat()
      const key = "channel:team:team:m000000"
      const page = { kind: "live", getState: () => ({ stream: "channel" }) }
      const row = { _history_key: key, message_id: "m1", sender: "a", content: "hi" }
      chat._applyHistoryPageRecords("ch:team", page, [row])
      const [original] = chat.messagesByTab["ch:team"]
      expect(original.id).toBe(`ch_${key}`)
      const more = history ? { history: true } : {}
      chat._handleChannelMessage({ ...said, message_id: "m1", ...more })
      expect(chat.messagesByTab["ch:team"]).toHaveLength(1)
      expect(chat.messagesByTab["ch:team"][0]).toBe(original)
      for (let twice = 0; twice < 2; twice++)
        chat._handleChannelMessage({ ...said, message_id: "m2", content: "new", ...more })
      expect(words(chat.messagesByTab["ch:team"])).toEqual(["hi", "new"])
    },
  )
})
