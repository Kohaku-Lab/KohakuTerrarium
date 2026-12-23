import { describe, expect, it } from "vitest"

import {
  creaturesOf,
  daySections,
  machineOf,
  projectSections,
  standingOf,
  timeUnderDay,
} from "./rowParts"

const t = (key, params) => (params ? `${key}:${JSON.stringify(params)}` : key)
const now = new Date(2026, 11, 23, 9, 0)
const at = (...parts) => new Date(...parts).toISOString()
const row = (key, over = {}) => ({ key, lastActive: "", createdAt: "", projectId: "", ...over })

describe("daySections", () => {
  const rows = [
    row("a", { lastActive: at(2026, 11, 23, 0, 5), createdAt: at(2026, 11, 1, 8, 0) }),
    row("b", { lastActive: at(2026, 11, 22, 23, 55), createdAt: at(2026, 11, 22, 8, 0) }),
    row("c", { lastActive: at(2026, 11, 21, 23, 59), createdAt: at(2026, 11, 23, 8, 0) }),
    row("d"),
  ]
  const shape = (sections) => sections.map((s) => [s.title, s.rows.map(({ row }) => row.key)])

  it("goes by the calendar day, not by hours passed; no date is earlier", () => {
    expect(shape(daySections(rows, "last_active", t, now))).toEqual([
      ["history.today", ["a"]],
      ["sessions.yesterday", ["b"]],
      ["history.earlier", ["c", "d"]],
    ])
  })

  it("goes by the start of a session when the newest come first", () => {
    const sorted = [rows[2], rows[1], rows[0]]
    expect(shape(daySections(sorted, "created_at", t, now))).toEqual([
      ["history.today", ["c"]],
      ["sessions.yesterday", ["b"]],
      ["history.earlier", ["a"]],
    ])
  })

  it("calls a moment ahead of this clock today", () => {
    const ahead = row("x", { lastActive: at(2026, 11, 24, 1, 0) })
    expect(daySections([ahead], "last_active", t, now)[0].id).toBe("today")
  })
})

it("writes the time for today and yesterday, the date before, the year only of another one", () => {
  expect(timeUnderDay(at(2026, 11, 22, 22, 31), now)).toMatch(/31/)
  expect(timeUnderDay(at(2026, 11, 18, 22, 31), now)).toMatch(/18/)
  expect(timeUnderDay(at(2026, 11, 18, 22, 31), now)).not.toMatch(/31|2026/)
  expect(timeUnderDay(at(2025, 11, 18), now)).toMatch(/2025/)
  expect(timeUnderDay("", now)).toBe("")
  expect(timeUnderDay("nonsense", now)).toBe("")
})

it("never puts rows read later into a heading further up", () => {
  const rows = ["p", "q", "p", "q", "p"].map((id, i) =>
    row(`r${i}`, { projectId: id === "q" ? "" : id, projectName: "Pea" }),
  )
  const read = (list) =>
    projectSections(list, "last_active", t, 3, now).map((s) => [
      s.title,
      s.rows.map(({ row }) => row.key),
    ])
  expect(read(rows.slice(0, 3))).toEqual([
    ["Pea", ["r0", "r2"]],
    ["lab.history.noProject", ["r1"]],
  ])
  expect(read(rows).slice(0, 2)).toEqual(read(rows.slice(0, 3)))
  expect(read(rows).slice(2)).toEqual([
    ["lab.history.noProject", ["r3"]],
    ["Pea", ["r4"]],
  ])
})

it("names the machine a session runs on now, else the last one, never the server's own", () => {
  expect(machineOf({ node: "desk" })).toBe("desk")
  expect(machineOf({ node: "desk", live: { node_id: "laptop" } })).toBe("laptop")
  expect(machineOf({ node: "desk", live: { node_id: "_host" } })).toBe("")
  expect(machineOf({ node: "" })).toBe("")
})

it("shows each creature of a running session as it is, of a saved one at rest", () => {
  const live = {
    creatures: [
      { creature_id: "1", name: "lead", turn: { state: "running" } },
      { creature_id: "2", name: "coder", turn: { state: "failed" } },
      { creature_id: "3", name: "scout", turn: { state: "idle" }, paused: true },
      { creature_id: "4", name: "critic", turn: null },
    ],
  }
  expect(creaturesOf({ live, agentNames: ["lead"] }).map((c) => c.status)).toEqual([
    "busy",
    "error",
    "paused",
    "idle",
  ])
  const saved = { live: null, agentNames: ["lead", "coder"] }
  expect(creaturesOf(saved)).toEqual([
    { id: "lead", name: "lead", status: "stopped" },
    { id: "coder", name: "coder", status: "stopped" },
  ])
  expect(creaturesOf({ ...saved, status: "away" })[0].status).toBe("away")
})

it("says where a session stands, and nothing of one the user ended", () => {
  expect(standingOf({ live: {}, status: "crashed" }).id).toBe("running")
  expect(standingOf({ status: "running" }).id).toBe("running")
  expect(standingOf({ status: "crashed" }).text).toBe("history.interrupted")
  expect(standingOf({ status: "shutdown" }).text).toBe("history.interrupted")
  expect(standingOf({ status: "away" }).icon).toBe("i-carbon-cloud-offline")
  expect(standingOf({ status: "" })).toBeNull()
})

it("says of a last turn that went wrong, running or not, but first that it was interrupted", () => {
  const said = (row) => standingOf({ ...row, failed: true }).text
  expect(said({ live: {} })).toBe("history.failed")
  expect(said({ status: "" })).toBe("history.failed")
  expect(said({ status: "crashed" })).toBe("history.interrupted")
})
