import { describe, expect, it } from "vitest"
import { computed, reactive } from "vue"

import {
  eventRows,
  filterRows,
  logRows,
  rowKinds,
  rowPayload,
  rowSources,
  runRows,
} from "./debugModel"
import { lineDiff } from "../../../../design/diff/lineDiff"
import { _replayEvents } from "@/features/chat/store/chat"

describe("debug rows", () => {
  it("shows the record of an agent beside a creature newest first, without the noise", () => {
    const calls = [{ id: "c1", function: { name: "jot" } }]
    const events = [
      { type: "agent_attached", system_prompt: "WATCH the shore." },
      { type: "user_message", content: [{ type: "text", text: "A pelican landed" }] },
      { type: "processing_start" },
      { type: "text_chunk", content: "No" },
      { type: "assistant_message", message: { content: "", tool_calls: calls } },
      { type: "tool_call", name: "jot", args: { text: "gulls" } },
      { type: "tool_result", name: "jot", output: "written" },
      { type: "token_usage", prompt_tokens: 50, completion_tokens: 5 },
      { type: "processing_error", error: "out of money" },
    ].map((event, at) => ({ ...event, event_id: at + 1, ts: 1_790_000_000 + at }))
    const rows = runRows(events)
    expect(rows.map((row) => [row.kind, row.preview.replace(/\s+/g, " ")])).toEqual([
      ["processing_error", "out of money"],
      ["tokens", "50 → 5"],
      ["result", "written"],
      ["tool", '{ "text": "gulls" }'],
      ["user", "A pelican landed"],
      ["prompt", "WATCH the shore."],
    ])
    expect(rowPayload(rows[0])).toEqual(events.at(-1))
    expect(filterRows(rows, { query: "gulls" })).toHaveLength(1)
  })

  it("merges every conversation's messages newest first, keeping order for equal times", () => {
    const rows = eventRows({
      root: [
        { id: 1, role: "user", content: "hi", timestamp: "2026-10-08T10:00:00Z" },
        { id: 9, role: "assistant", parts: [], timestamp: "2026-10-08T10:00:01Z" },
        {
          id: 2,
          role: "assistant",
          parts: [{ type: "text", content: "hello" }],
          timestamp: "2026-10-08T10:00:05Z",
        },
      ],
      "ch:tasks": [{ id: 3, role: "channel", content: "go", timestamp: "2026-10-08T10:00:03Z" }],
    })
    expect(rows.map((r) => r.key)).toEqual(["root:2", "ch:tasks:3", "root:1"])
    expect(rows[0].preview).toBe("hello")
    expect(rows.map((r) => r.tab)).toEqual(["root", "#tasks", "root"])
  })

  it("gives what was read from the history the time it happened", () => {
    const at = (type, ts, more = {}) => ({ type, ts, _history_key: `${type}${ts}`, ...more })
    const { messages } = _replayEvents(
      [],
      [
        at("user_input", 100, { content: "hi" }),
        at("processing_start", 101),
        at("text_chunk", 102, { content: "hello" }),
        at("processing_end", 103),
        at("processing_error", 104, { error: "broken" }),
      ],
    )
    const rows = eventRows({ root: messages })
    expect(rows.map((r) => [r.kind, r.ts])).toEqual([
      ["error", 104000],
      ["assistant", 101000],
      ["user", 100000],
    ])
  })

  it("labels the privileged node's root conversation with its real name", () => {
    const rows = eventRows(
      {
        root: [
          { id: 1, role: "user", content: "hi" },
          { id: 2, role: "user", content: "x" },
        ],
      },
      "lead",
    )
    expect(rows.map((r) => [r.key, r.tab])).toEqual([
      ["root:2", "lead"],
      ["root:1", "lead"],
    ])
    expect(filterRows(rows, { query: "lead" })).toHaveLength(2)
  })

  it("filters by kind and case-insensitive text, and lists kinds", () => {
    const rows = logRows([
      { level: "info", module: "kt.api", text: "Started", source: "server" },
      { level: "error", module: "kt.llm", text: "Rate limited", source: "creatures" },
    ])
    expect(filterRows(rows, { query: "RATE" }).map((r) => r.module)).toEqual(["kt.llm"])
    expect(filterRows(rows, { kind: "info" }).map((r) => r.module)).toEqual(["kt.api"])
    expect(filterRows(rows)).toBe(rows)
    expect(rowKinds(rows)).toEqual(["error", "info"])
    expect(filterRows(rows, { source: "creatures" }).map((r) => r.module)).toEqual(["kt.llm"])
    expect(rowSources(rows)).toEqual(["server", "creatures"])
    expect(rowSources(rows.slice(0, 1))).toEqual(["server"])
  })

  it("keys log rows by line sequence so a trimmed buffer keeps row identity", () => {
    const lines = [1, 2, 3].map((seq) => ({ seq, level: "info", text: `l${seq}` }))
    const first = logRows(lines)
    const trimmed = logRows(lines.slice(1))
    expect(trimmed.map((r) => r.key)).toEqual(["log:2", "log:3"])
    expect(trimmed[0]).toBe(first[1])
  })

  it("follows a streaming tail message without rebuilding older rows", () => {
    const tail = reactive({ id: 2, role: "assistant", parts: [{ type: "text", content: "he" }] })
    const byTab = reactive({ root: [{ id: 1, role: "user", content: "hi" }, tail] })
    const rows = computed(() => eventRows(byTab))
    const before = rows.value
    expect(before.find((r) => r.key === "root:2").preview).toBe("he")
    tail.parts[0].content = "hello"
    const after = rows.value
    expect(after.find((r) => r.key === "root:2").preview).toBe("hello")
    expect(after.find((r) => r.key === "root:1")).toBe(before.find((r) => r.key === "root:1"))
  })
})

describe("lineDiff", () => {
  const kinds = (a, b) => lineDiff(a, b).map((l) => `${l.kind}:${l.text}`)

  it("marks a changed line as removed then added, and keeps repeated lines aligned", () => {
    expect(kinds("x\nsame\nx", "x\nother\nx")).toEqual([
      "same:x",
      "del:same",
      "add:other",
      "same:x",
    ])
    expect(kinds("a\na", "a")).toEqual(["same:a", "del:a"])
  })
})
