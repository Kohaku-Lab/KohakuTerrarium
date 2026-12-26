// @vitest-environment node
import { describe, expect, it } from "vitest"

import {
  inboundGrouper,
  inboundOf,
  inboundRuns,
  sendersOf,
  waitingInboundOf,
} from "./inboundGroups"
import { waitingCount, waitingRows } from "./waitingEvents"

const direct = (id, from, preview) => ({
  id,
  role: "wire_inbound",
  from,
  preview,
  withContent: true,
})
const said = (id, sender, text) => ({
  id,
  role: "trigger",
  channel: "team",
  sender,
  triggerContent: text,
})

describe("messages of other creatures", () => {
  it("reads a direct and a channel message alike, and no real trigger", () => {
    expect(inboundOf(direct("a", "alice", "one"))).toMatchObject({
      from: "alice",
      channel: "",
      text: "one",
      ping: false,
    })
    expect(inboundOf(said("b", "carol", "two"))).toMatchObject({
      from: "carol",
      channel: "team",
      text: "two",
    })
    expect(inboundOf(said("p", "carol", [{ type: "text", text: "in parts" }])).text).toBe(
      "in parts",
    )
    expect(inboundOf({ id: "t", role: "trigger", content: "clock", triggerContent: "tick" })).toBe(
      null,
    )
    expect(waitingInboundOf({ id: "t", kind: "trigger", from: "clock", preview: "tick" })).toBe(
      null,
    )
  })

  it("groups neighbours only, whoever sent them", () => {
    const rows = [
      direct("a", "alice", "1"),
      said("b", "carol", "2"),
      { role: "trigger" },
      direct("c", "alice", "3"),
      { role: "assistant" },
      { role: "assistant" },
    ]
    expect(inboundRuns(rows, inboundOf)).toEqual([
      [0, 2],
      [2, 3],
      [3, 4],
      [4, 5],
      [5, 6],
    ])
  })

  it("counts by sender in the order in which they first wrote", () => {
    const messages = [said("a", "", "x"), direct("b", "bob", "y"), direct("c", "bob", "z")].map(
      inboundOf,
    )
    expect(sendersOf(messages)).toEqual([
      { name: "#team", count: 1 },
      { name: "bob", count: 2 },
    ])
  })

  it("keeps the group object while its messages are the same, with their details of now", () => {
    const groupOf = inboundGrouper()
    const messages = [direct("a", "alice", "1"), direct("b", "alice", "2")]
    const group = groupOf([...messages])
    expect(groupOf([...messages])).toBe(group)
    messages[1]._historyDetails = ["k"]
    expect(group._historyDetails).toEqual(["k"])
    expect(groupOf([...messages, direct("c", "alice", "3")]).messages).toHaveLength(3)
  })

  it("shares a waiting row, which a queued message of the user parts", () => {
    const own = { id: "u", eventId: "mine", content: "hi" }
    const event = (id, kind, more = {}) => ({ id, kind, from: "alice", preview: id, ...more })
    const waiting = [
      event("e1", "message"),
      event("e2", "channel", { channel: "team" }),
      { id: "mine", kind: "user" },
      event("e3", "wire"),
      event("e4", "job"),
    ]
    const rows = waitingRows([own], waiting)
    expect(rows.map((row) => row.messages?.map((m) => m.text) || row.id)).toEqual([
      ["e1", "e2"],
      "u",
      "e3",
      "e4",
    ])
    expect(waitingCount(rows)).toBe(5)
    expect(rows[1]).toBe(own)
  })
})
