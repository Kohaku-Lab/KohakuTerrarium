// @vitest-environment node
import { describe, it, expect } from "vitest"

import { computeRenderGroups, summarizeBatch } from "./chatToolGrouping"

function tool(id, name = "read", { status = "done", kind = "tool", ...more } = {}) {
  return { type: "tool", id, name, kind, status, ...more }
}
function text(id, content = "hi") {
  return { type: "text", id, content }
}
const thought = (id, content = "hm") => ({ type: "reasoning", id, text: content })

/** The ids of what is drawn; a batch as the list of its own. */
const drawn = (parts, options) =>
  computeRenderGroups(parts, options).map((group) =>
    group.type === "tool-batch" ? group.parts.map((part) => part.id) : group.part.id,
  )

describe("computeRenderGroups", () => {
  const [a, b, c] = ["a", "b", "c"].map((id) => tool(id))
  const [t1, t2] = ["t1", "t2"].map((id) => thought(id))
  const question = tool("q", "ask", { kind: "question" })
  const helper = tool("s", "explore", { kind: "subagent" })
  const picture = { type: "image_url", id: "p", image_url: { url: "p.png" } }
  it.each([
    ["one thought", [t1], ["t1"]],
    ["one call", [a], ["a"]],
    ["one of each", [t1, a], [["t1", "a"]]],
    ["the call first", [a, t1], [["a", "t1"]]],
    ["two calls", [a, b], [["a", "b"]]],
    ["thoughts without a call", [t1, t2], ["t1"]],
    ["thought, call, twice", [t1, a, t2, b], [["t1", "a", "t2", "b"]]],
    ["several, and blank text", [a, t1, text("x", "\n"), t2, b], [["a", "t1", "t2", "b"]]],
    ["words after it", [t1, a, b, t2, text("x", "Done.")], [["t1", "a", "b", "t2"], "x"]],
    ["words between", [a, t1, text("x", "Now b."), t2, b], [["a", "t1"], "x", ["t2", "b"]]],
    ["a sub-agent between", [a, b, t1, helper, t2, c], [["a", "b", "t1"], "s", ["t2", "c"]]],
    ["a question between", [a, b, t1, question, c], [["a", "b", "t1"], "q", "c"]],
    ["a picture between", [a, b, picture, t1, c], [["a", "b"], "p", ["t1", "c"]]],
  ])("calls and thoughts beside each other are one: %s", (_, parts, expected) => {
    expect(drawn(parts)).toEqual(expected)
    // While it is written it is drawn as it will stand.
    expect(drawn(parts, { writing: true })).toEqual(expected)
  })

  it("keeps every thought of several without a call", () => {
    const [{ part }] = computeRenderGroups([t1, t2])
    expect(part.parts).toEqual([t1, t2])
  })

  it("reads neither a thought nor the text that grows", () => {
    const unread = (part, field) =>
      Object.defineProperty(part, field, {
        get: () => {
          throw new Error("read")
        },
      })
    const growing = unread({ type: "reasoning", id: "t" }, "text")
    const words = unread({ type: "text", id: "x" }, "content")
    const [batch] = computeRenderGroups([growing, a, b, c, growing, words], { writing: true })
    expect(batch.tools).toEqual([a, b, c])
    expect(batch.id).toBe("batch_a")
  })

  it("uses the first tool's id as the batch id (stable across streaming)", () => {
    const parts3 = [tool("a"), tool("b"), tool("c")]
    const parts5 = [...parts3, tool("d"), tool("e")]
    expect(computeRenderGroups(parts3)[0].id).toBe("batch_a")
    expect(computeRenderGroups(parts5)[0].id).toBe("batch_a")
  })
})

describe("summarizeBatch", () => {
  it("counts per status across the batch", () => {
    const s = summarizeBatch([
      tool("a", "read"),
      tool("b", "read", { status: "running" }),
      tool("c", "bash", { status: "error" }),
      tool("d", "edit", { status: "interrupted" }),
      tool("e", "edit", { status: "weird" }),
    ])
    expect(s.counts).toEqual({
      done: 1,
      running: 1,
      error: 1,
      interrupted: 1,
      other: 1,
    })
    expect(s.total).toBe(5)
  })

  it("counts a call that the user refused as no error, as its own row shows it", () => {
    const refused = "ERROR: permgate: tool write blocked by user (deny)."
    const { counts } = summarizeBatch([
      tool("a", "write", { status: "error", result: refused }),
      tool("b", "bash", { status: "error", notStarted: true }),
      tool("c", "bash", { status: "error", result: "ERROR: exit 1" }),
    ])
    expect(counts).toMatchObject({ error: 1, interrupted: 2 })
  })
})
