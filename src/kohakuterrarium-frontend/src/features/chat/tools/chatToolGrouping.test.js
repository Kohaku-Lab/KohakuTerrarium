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
const drawn = (parts) =>
  computeRenderGroups(parts).map((group) =>
    group.type === "tool-batch" ? group.parts.map((part) => part.id) : group.part.id,
  )

describe("computeRenderGroups", () => {
  it("does not batch runs below threshold", () => {
    const parts = [tool("a"), tool("b")]
    const out = computeRenderGroups(parts)
    expect(out.every((g) => g.type === "part")).toBe(true)
    expect(out).toHaveLength(2)
  })

  it("batches a run of >= threshold tool parts", () => {
    const parts = [tool("a"), tool("b"), tool("c")]
    const out = computeRenderGroups(parts)
    expect(out).toHaveLength(1)
    expect(out[0].type).toBe("tool-batch")
    expect(out[0].tools).toHaveLength(3)
    expect(out[0].id).toBe("batch_a")
  })

  it("never batches subagent parts and treats them as a break", () => {
    const sa = { type: "tool", id: "sa", name: "agent_foo", kind: "subagent", status: "done" }
    const parts = [tool("a"), tool("b"), sa, tool("c"), tool("d"), tool("e")]
    const out = computeRenderGroups(parts)
    // a, b: 2 < threshold → flat.  sa: standalone.  c,d,e: 3 → batch.
    expect(out.map((g) => g.type)).toEqual(["part", "part", "part", "tool-batch"])
    expect(out[2].part.kind).toBe("subagent")
    expect(out[3].tools.map((t) => t.id)).toEqual(["c", "d", "e"])
  })

  it("breaks the run on a text part", () => {
    const parts = [tool("a"), tool("b"), tool("c"), text("t"), tool("d"), tool("e"), tool("f")]
    const out = computeRenderGroups(parts)
    expect(out.map((g) => g.type)).toEqual(["tool-batch", "part", "tool-batch"])
    expect(out[0].tools).toHaveLength(3)
    expect(out[2].tools).toHaveLength(3)
  })

  it("keeps calls together that only blank text parts, and the blank text after them", () => {
    const parts = [tool("a"), text("x", "\n"), tool("b"), text("y", " "), tool("c"), text("z", "")]
    const out = computeRenderGroups(parts)
    expect(out.map((g) => g.type)).toEqual(["tool-batch", "part"])
    expect(out[0].tools.map((t) => t.id)).toEqual(["a", "b", "c"])
  })

  const [a, b, c] = ["a", "b", "c"].map((id) => tool(id))
  const [t1, t2, t3] = ["t1", "t2", "t3"].map((id) => thought(id))
  const question = tool("q", "ask", { kind: "question" })
  const helper = tool("s", "explore", { kind: "subagent" })
  const picture = { type: "image_url", id: "p", image_url: { url: "p.png" } }
  it.each([
    ["one between two calls", [a, t1, b, t2, c], [["a", "t1", "b", "t2", "c"]]],
    ["several, and blank text", [a, t1, text("x", "\n"), t2, b, c], [["a", "t1", "t2", "b", "c"]]],
    ["one before the first call", [t1, a, b, c], ["t1", ["a", "b", "c"]]],
    ["one after the last call", [a, t1, b, c, t2], [["a", "t1", "b", "c"], "t2"]],
    ["the same, once a call follows", [a, b, c, t2, tool("d")], [["a", "b", "c", "t2", "d"]]],
    [
      "blank text and thoughts at the end",
      [a, b, c, t1, text("x", " "), t2],
      [["a", "b", "c"], "t1", "x", "t2"],
    ],
    ["it does not count", [a, t1, t2, b, t3], ["a", "t1", "t2", "b", "t3"]],
    ["words between", [a, t1, text("x", "Now b."), b, c], ["a", "t1", "x", "b", "c"]],
    ["a sub-agent between", [a, b, t1, helper, t2, c], ["a", "b", "t1", "s", "t2", "c"]],
    ["a question between", [a, b, t1, question, c], ["a", "b", "t1", "q", "c"]],
    ["a picture between", [a, b, picture, t1, c], ["a", "b", "p", "t1", "c"]],
  ])("a thought belongs to the calls around it: %s", (_, parts, expected) => {
    expect(drawn(parts)).toEqual(expected)
  })

  it("counts calls only, and does not read a thought", () => {
    const growing = { type: "reasoning", id: "t" }
    Object.defineProperty(growing, "text", {
      get: () => {
        throw new Error("read")
      },
    })
    const [batch] = computeRenderGroups([a, growing, b, c, growing])
    expect(batch.tools).toEqual([a, b, c])
    expect(batch.id).toBe("batch_a")
  })

  it("uses the first tool's id as the batch id (stable across streaming)", () => {
    const parts3 = [tool("a"), tool("b"), tool("c")]
    const parts5 = [...parts3, tool("d"), tool("e")]
    expect(computeRenderGroups(parts3)[0].id).toBe("batch_a")
    expect(computeRenderGroups(parts5)[0].id).toBe("batch_a")
  })

  it("emits the trailing run when input ends mid-batch", () => {
    const parts = [text("t"), tool("a"), tool("b"), tool("c")]
    const out = computeRenderGroups(parts)
    expect(out.map((g) => g.type)).toEqual(["part", "tool-batch"])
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
