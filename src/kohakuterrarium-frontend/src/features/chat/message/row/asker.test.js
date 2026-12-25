import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"

import { _replayEvents } from "@/features/chat/store/chat"
import { askerOf, stopperOf } from "./asker"

const t = (key, params) => (params ? `${key}:${params.name}` : key)
const at = (turn, id, more) => ({ event_id: id, turn_index: turn, branch_id: 1, ...more })

describe("who said it in a session that somebody gave", () => {
  beforeEach(() => setActivePinia(createPinia()))

  it("names the giver on their words and their stop, and the user on their own", () => {
    const mia = { written_by: "mia" }
    const { messages } = _replayEvents(
      [],
      [
        at(1, 1, { type: "user_input", content: "hers", ...mia }),
        at(1, 2, { type: "user_message", content: "hers", ...mia }),
        at(1, 3, { type: "processing_start" }),
        at(1, 4, { type: "user_input_injected", content: "hers too", ...mia }),
        at(1, 5, { type: "activity:interrupt", stopped_by: "user", ...mia }),
        at(1, 6, { type: "processing_end" }),
        at(2, 7, { type: "user_input", content: "his" }),
        at(2, 8, { type: "user_message", content: "his" }),
        at(2, 9, { type: "processing_start" }),
        at(2, 10, { type: "activity:interrupt", stopped_by: "user" }),
      ],
    )
    const said = messages
      .filter((one) => one.role === "user")
      .map((one) => [one.content, askerOf(one, t)])
    expect(said).toEqual([
      ["hers", "mia"],
      ["hers too", "mia"],
      ["his", "chat.you"],
    ])
    expect(
      messages.filter((one) => one.role === "stopped").map((one) => stopperOf(one, t)),
    ).toEqual(["chat.row.stoppedBy:mia", "chat.row.stoppedByYou"])
  })
})
