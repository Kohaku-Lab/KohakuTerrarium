// @vitest-environment node
import { describe, expect, it } from "vitest"

import { nextToolDraft } from "./toolDraft.js"

const at = { turn_index: 1, branch_id: 2 }
const progress = (part, text, more = {}) => ({
  type: "tool_args_progress",
  name: "canvas",
  index: 0,
  chars: 50,
  draft: { part, text, pearl: "", kind: "page", title: "Plan" },
  ...at,
  ...more,
})
const start = { type: "activity", activity_type: "tool_start", name: "canvas[a1]" }
const kept = {
  type: "pearl_version",
  pearl_id: "w1",
  version_id: "v1",
  title: "Plan",
  made_by: "creature",
}
const run = (...frames) => frames.reduce(nextToolDraft, null)

describe("tool draft", () => {
  it("joins the parts and starts again for a new text or call", () => {
    const draft = run(progress(0, "<h1>"), progress(1, "Plan"))
    expect(draft).toMatchObject({ text: "<h1>Plan", kind: "page", title: "Plan", ...at })
    expect(nextToolDraft(draft, progress(0, "<p>")).text).toBe("<p>")
    expect(nextToolDraft(draft, progress(0, "# b", { index: 1 })).text).toBe("# b")
  })

  it("shows no text with a hole, but the whole one a late viewer gets", () => {
    expect(run(progress(3, "end"))).toBe(null)
    expect(run(progress(0, "a"), progress(2, "c"))).toBe(null)
    const whole = progress(3, "")
    whole.draft = { ...whole.draft, text: "all of it", whole: true }
    expect(run(whole, progress(4, "!")).text).toBe("all of it!")
  })

  it("keeps the text until the pearl it became is known", () => {
    const written = run(progress(0, "a"), kept, start)
    expect(written).toMatchObject({ text: "a", finished: true })
    expect(written.versionId).toBe(undefined)
    expect(nextToolDraft(written, { ...kept, made_by: "user" })).toBe(written)
    expect(nextToolDraft(written, { ...kept, title: "Other" })).toBe(written)
    const change = { ...written, pearl: "w7", title: "" }
    expect(nextToolDraft(change, kept)).toBe(change)
    expect(nextToolDraft(change, { ...kept, pearl_id: "w7" }).pearlId).toBe("w7")
    const done = nextToolDraft(written, kept)
    expect(done).toMatchObject({ pearlId: "w1", versionId: "v1" })
    expect(nextToolDraft(done, { type: "processing_end" })).toBe(done)
    expect(nextToolDraft(done, { type: "processing_start" })).toBe(null)
  })

  it("goes on while other calls start, fail and end", () => {
    const activity = (activity_type, name) => ({ type: "activity", activity_type, name })
    const frames = [
      progress(0, "a"),
      activity("tool_start", "read[r1]"),
      activity("tool_error", "read[r1]"),
      progress(1, "b"),
      // An earlier call of the same tool starts while this one is written.
      activity("tool_start", "canvas[a0]"),
      progress(2, "c"),
    ]
    expect(run(...frames)).toMatchObject({ text: "abc", finished: false })
    // Calls that start together: the last one is the one written last.
    const written = run(...frames, activity("tool_start", "canvas[a0]"), start)
    expect(nextToolDraft(written, activity("tool_done", "canvas[a0]"))).toBe(written)
    expect(nextToolDraft(written, activity("tool_done", "canvas[a1]"))).toBe(null)
    const done = nextToolDraft(written, kept)
    expect(nextToolDraft(done, activity("tool_done", "canvas[a1]"))).toBe(done)
  })

  it("ends with a stopped turn, a failed call and a request that starts again", () => {
    const draft = run(progress(0, "a"))
    for (const type of ["processing_end", "processing_error", "idle"])
      expect(nextToolDraft(draft, { type })).toBe(null)
    const failed = { type: "activity", activity_type: "tool_error", name: "canvas[a1]" }
    expect(nextToolDraft(draft, failed)).toBe(draft)
    expect(nextToolDraft(nextToolDraft(draft, start), failed)).toBe(null)
    expect(nextToolDraft(draft, { type: "model_recovery", phase: "waiting" })).toBe(null)
    expect(nextToolDraft(draft, { type: "model_recovery", phase: null })).toBe(draft)
    const size = { type: "tool_args_progress", name: "canvas", index: 0, chars: 9 }
    expect(nextToolDraft(draft, size)).toBe(draft)
  })
})
