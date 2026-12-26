/**
 * What the chosen branches show of a record, and where the arrows between them stand: at
 * the question when it was edited, at the answer when it was asked for again.
 */

import { describe, expect, it } from "vitest"

import { _replayEvents } from "@/features/chat/store/chat"

/** A record that grows; every method takes one step of it. */
function record() {
  const events = []
  const add = (type, at, more = {}) =>
    events.push({ type, event_id: events.length + 1, ...at, ...more })
  const text = (at, content) => add("text_chunk", at, { content, chunk_seq: 0 })
  return {
    events,
    add,
    /** One answer to one question; `below` is the way of branches to it. */
    turn(turn_index, branch_id, question, answer, { below, error } = {}) {
      const at = { turn_index, branch_id, ...(below && { parent_branch_path: below }) }
      for (const type of ["user_input", "user_message"]) add(type, at, { content: question })
      add("processing_start", at)
      if (answer) text(at, answer)
      if (error) add(error.type, at, { error_type: "APIError", error: "boom", ...error })
      add("processing_end", at)
      return this
    },
    /** What a creature says by itself, between the turns. */
    alone(content) {
      add("processing_start")
      if (content) text({}, content)
      add("processing_end")
      return this
    },
  }
}

const NAVIGATORS = {
  user: ["currentUserGroupIdx", "userGroupCount"],
  assistant: ["currentAssistantIdx", "assistantBranchCount"],
}
/** Every row that says something as its text, with the arrows `<n/m>` where they stand. */
function shown(events, view) {
  return _replayEvents([], events, view).messages.flatMap((row) => {
    const [at, of] = NAVIGATORS[row.branchAnchor] ?? []
    const arrows = at ? ` <${row[at] + 1}/${row[of]}>` : ""
    const own = { user: row.content, assistant: row.parts?.map((part) => part.content).join("") }
    const text = row.role in own ? own[row.role] : (row.label ?? row.role)
    return text ? [text + arrows] : []
  })
}

describe("a question with two answers and what followed on the second", () => {
  const { events } = record()
    .turn(1, 1, "hi", "1a")
    .turn(1, 2, "hi", "2a")
    .turn(2, 1, "next", "first", { below: [[1, 2]] })
    .turn(2, 2, "next", "second", { below: [[1, 2]] })

  it.each([
    [undefined, ["hi", "2a <2/2>", "next", "second <2/2>"]],
    [{ 1: 1 }, ["hi", "1a <1/2>"]],
    [{ 1: 2, 2: 1 }, ["hi", "2a <2/2>", "next", "first <1/2>"]],
  ])("%o shows %j", (view, rows) => expect(shown(events, view)).toEqual(rows))

  it.each([undefined, null])("is the same in older records, where the way is %s", (way) => {
    const old = events.map((event) => ({ ...event, parent_branch_path: way }))
    expect(shown(old, { 1: 1 })).toEqual(["hi", "1a <1/2>"])
  })

  it("every answer knows the turn and branch it is from", () => {
    const answers = _replayEvents([], events).messages.filter((row) => row.role === "assistant")
    expect(answers.map((row) => [row.turnIndex, row.branchId])).toEqual([
      [1, 2],
      [2, 2],
    ])
  })
})

describe("the arrows", () => {
  it("stand at a question that was edited, and at each answer that was asked for again", () => {
    const edited = record().turn(1, 1, "hi", "a1").turn(1, 2, "hello", "a2")
    expect(shown(edited.events)).toEqual(["hello <2/2>", "a2"])
    edited.turn(1, 3, "hello", "a3")
    expect(shown(edited.events)).toEqual(["hello <2/2>", "a3 <2/2>"])
  })

  it.each([
    ["processing_error", {}],
    ["activity", { activity_type: "processing_error" }],
  ])("stand at the error of an answer that has no text (%s)", (type, more) => {
    const { events } = record()
      .turn(1, 1, "hi", "good")
      .turn(1, 2, "hi", "", { error: { type, ...more } })
      .turn(1, 3, "hi", "good again")
    expect(shown(events, { 1: 2 })).toEqual(["hi", "error <2/3>"])
    const error = _replayEvents([], events, { 1: 2 }).messages.at(-1)
    expect(error).toMatchObject({ turnIndex: 1, branchId: 2, branches: [1, 2, 3], latestBranch: 3 })
  })

  it("stand at the text where there is some, also behind a summary of earlier turns", () => {
    const { events, add, turn } = record().turn(1, 1, "old", "old1").turn(1, 2, "old", "old2")
    const range = { replaced_from_event_id: 1, replaced_to_event_id: events.length }
    add("compact_replace", {}, { round: 1, summary_text: "S", messages_compacted: 4, ...range })
    turn(2, 1, "hi", "good")
    turn(2, 2, "hi", "partial", { error: { type: "processing_error" } })
    turn(2, 3, "hi", "good again")
    expect(shown(events, { 2: 2 })).toEqual(["compact", "hi", "partial <2/3>", "error"])
  })
})

describe("what a creature says between the turns", () => {
  it("is of no turn, and leaves those of the others alone", () => {
    const talk = record().alone("boot").turn(1, 1, "u1", "a1").alone("again")
    const { events } = talk.turn(2, 1, "u2", "a2").alone("").turn(3, 1, "u3", "a3")
    expect(shown(events)).toEqual(["boot", "u1", "a1", "again", "u2", "a2", "u3", "a3"])
    const { messages } = _replayEvents([], events)
    const answers = messages.filter((row) => row.parts?.[0]?.content)
    expect(answers.map((row) => [row.parts[0].content, row.turnIndex, row.branchId])).toEqual([
      ["boot", undefined, undefined],
      ["a1", 1, 1],
      ["again", undefined, undefined],
      ["a2", 2, 1],
      ["a3", 3, 1],
    ])
  })

  it.each([
    [1, "first <1/2>"],
    [2, "second <2/2>"],
  ])(
    "stays behind the answer of branch %i, with its notice, and before the next turn",
    (branch, answer) => {
      const talk = record().alone("boot").turn(1, 1, "u1", "first").alone("wake")
      talk.add("background_result", {}, { label: "job done" })
      talk.turn(1, 2, "u1", "second")
      const rows = ["boot", "u1", answer, "wake", "job done"]
      expect(shown(talk.events, { 1: branch })).toEqual(rows)
      talk.alone("between").turn(2, 1, "u2", "third", { below: [[1, branch]] })
      expect(shown(talk.events, { 1: branch })).toEqual([...rows, "between", "u2", "third"])
    },
  )
})

describe("records of older versions", () => {
  const at = { turn_index: 1, branch_id: 1 }
  it("keep the turn of an answer that no frame began", () => {
    const { events, add } = record()
    add("user_message", at, { content: "hi" })
    for (const [chunk_seq, content] of ["reply", " more"].entries())
      add("text_chunk", at, { content, chunk_seq })
    expect(shown(events)).toEqual(["hi", "reply more"])
    expect(_replayEvents([], events).messages[1]).toMatchObject({ turnIndex: 1, branchId: 1 })
  })

  it("show once what was written twice", () => {
    const { events, add } = record()
    add("user_message", at, { content: "why?" })
    for (const [chunk_seq, content] of ["Root", " cause"].entries())
      for (const ts of [1, 2]) add("text_chunk", at, { content, chunk_seq, ts })
    for (const ts of [3, 4]) add("tool_call", at, { name: "read", call_id: "j", args: {}, ts })
    const { messages, pendingJobs } = _replayEvents([], events)
    expect(messages[1].parts.map((part) => part.content ?? part.name)).toEqual([
      "Root cause",
      "read",
    ])
    expect(Object.keys(pendingJobs)).toEqual(["j"])
  })
})
