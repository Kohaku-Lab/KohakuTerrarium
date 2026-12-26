import { expect, it } from "vitest"

import { _replayEvents } from "@/features/chat/store/chat"
import { openChat, useFreshChat, words } from "../openChat"

useFreshChat()

const STARTED = { type: "compact_start", round: 4, because: "idle" }
const DONE = { type: "compact_complete", round: 4, summary: "S", messages_compacted: 7 }
const SKIPPED = { type: "compact_skipped", round: 4, reason: "conversation_changed", error: "away" }
const LATER = { type: "user_input", content: "later" }

/** The rows of the same events, heard live and drawn from the record. */
function both(events) {
  const chat = openChat()
  for (const { type, ...data } of events)
    if (type === "user_input") chat.messagesByTab.main.push({ role: "user", ...data })
    else chat._handleActivity("main", { activity_type: type, ...data })
  return [chat.messagesByTab.main, _replayEvents([], events).messages]
}

const begun = { role: "compact", round: 4, because: "idle" }
it.each([
  ["is running", [STARTED], [{ ...begun, status: "running" }]],
  ["is done", [STARTED, DONE], [{ ...begun, status: "done", summary: "S", messagesCompacted: 7 }]],
  [
    "was not possible",
    [STARTED, SKIPPED],
    [{ ...begun, status: "skipped", reason: "conversation_changed", error: "away" }],
  ],
  [
    "is tried again later",
    [STARTED, SKIPPED, LATER, STARTED, DONE],
    [{ status: "skipped" }, { role: "user" }, { status: "done" }],
  ],
])("a round that %s, live and after a reload", (_how, events, rows) => {
  for (const shown of both(events)) expect(shown).toMatchObject(rows)
})

it.each([
  [DONE, "done"],
  [SKIPPED, "skipped"],
])("does not cut an answer in two when it ends in the middle", (end, status) => {
  const { messages } = _replayEvents(
    [],
    [
      ...[{ type: "user_input", content: "first" }, STARTED, LATER, { type: "processing_start" }],
      ...[{ type: "text_chunk", content: "The answer " }, end],
      ...[{ type: "text_chunk", content: "is whole." }, { type: "processing_end" }],
    ],
  )
  const answers = messages.filter((row) => row.role === "assistant")
  expect(words(answers)).toEqual(["The answer is whole."])
  expect(messages.find((row) => row.role === "compact").status).toBe(status)
})
