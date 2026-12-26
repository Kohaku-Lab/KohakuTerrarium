// @vitest-environment node
import { describe, expect, it } from "vitest"

import { carriedEvents } from "./carry.js"

function branch(id, ...rows) {
  return rows.map(([type, content, extra]) => ({
    type,
    content,
    turn_index: 2,
    branch_id: id,
    ...extra,
  }))
}

const QUESTION = [
  ["user_input", "question"],
  ["user_message", "question"],
]
const EARLY = [
  ["processing_start"],
  ["text_chunk", "early"],
  ["token_usage", undefined, { prompt_tokens: 5 }],
  ["processing_end"],
]

const said = (events) => events.map((evt) => evt.content ?? evt.type)

describe("carriedEvents", () => {
  it("keeps the earlier answers and what joined, and not the last answer", () => {
    const events = [
      ...branch(
        1,
        ...QUESTION,
        ...EARLY,
        ["inbound_message", "note"],
        ["processing_start"],
        ["text_chunk", "first"],
        ["user_input_injected", "and this"],
        ["text_chunk", "more"],
        ["processing_end"],
      ),
      ...branch(2, ...QUESTION, ["processing_start"], ["text_chunk", "other"]),
    ]
    expect(said(carriedEvents(events, 2, 1))).toEqual([
      "processing_start",
      "early",
      "processing_end",
      "note",
      "and this",
    ])
  })

  it("keeps nothing of a turn with one answer", () => {
    const events = branch(1, ...QUESTION, ["processing_start"], ["text_chunk", "first"])
    expect(carriedEvents(events, 2, 1)).toEqual([])
    expect(carriedEvents(events, 2, undefined)).toEqual([])
  })

  it("does not take a repeated answer for the last one", () => {
    const early = EARLY.map(([type, content, extra]) => [
      type,
      content,
      { ...extra, carried: true },
    ])
    const events = branch(2, ...QUESTION, ...early)
    expect(said(carriedEvents(events, 2, 2))).toEqual([
      "processing_start",
      "early",
      "processing_end",
    ])
  })
})
