// @vitest-environment node
import { expect, it } from "vitest"

import { channelRow } from "./channelRow"

it("makes the same row of a live frame and of a recorded message", () => {
  const quote = { sender: "human", sender_id: "", text: "Who?" }
  const who = { sender: "ann", sender_id: "ann_1", answered_by: ["bob"] }
  const model = "openai/gpt-6.3-astra@reasoning=high"
  const source = { message_id: "m2", ...who, reply_to: "m1", quote, model }
  const body = { content: "me" }
  const row = channelRow({ ...source, ts: 1766512646.5 }, body, "x")
  expect(row).toEqual({
    id: "x",
    message_id: "m2",
    role: "channel",
    sender: "ann",
    senderId: "ann_1",
    content: "me",
    replyTo: "m1",
    quote,
    answeredBy: ["bob"],
    model,
    timestamp: new Date(1766512646500).toISOString(),
  })
})

it("takes the time as text without seconds, and none that is no time", () => {
  const timeOf = (source) => channelRow(source, {}, "x").timestamp
  expect(timeOf({ timestamp: "2026-12-23T17:57:26.892823" })).toBe("2026-12-23T17:57:26.892823")
  expect(timeOf({ timestamp: "t" })).toBe("")
  expect(timeOf({})).toBe("")
})

it("shows an old message without these fields as one without a quote", () => {
  const row = channelRow({ sender: "human" }, { content: "old" }, "x")
  expect(row).toMatchObject({ senderId: "", replyTo: "", quote: null })
  expect(row).not.toHaveProperty("message_id")
  expect(row).not.toHaveProperty("model")
})
