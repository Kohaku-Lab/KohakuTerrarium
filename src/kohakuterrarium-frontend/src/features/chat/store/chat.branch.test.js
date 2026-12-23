/**
 * Pin: switching the live branch of an EARLIER turn must not erase
 * follow-up turns made under that branch's live subtree, AND nested
 * branching (turn N has its own branches under each branch of turn
 * N-1) must replay correctly.
 *
 * The user-facing bug:
 *   - State: turn 1 has branches 1 + 2; on branch 2 a follow-up turn
 *     2 was added. So events:
 *       (turn 1, branch 1)  user "hi" → assistant "1a"
 *       (turn 1, branch 2)  user "hi" → assistant "2a"   (regen)
 *       (turn 2, branch 1)  user "next" → assistant "next-a"
 *   - Default view (latest everywhere) should render
 *     [hi, 2a, next, next-a].
 *   - Switching turn 1 → branch 1 should keep follow-up turns whose
 *     ``parent_branch_path`` is consistent with branch 1 of turn 1.
 *     If the follow-up was made on branch 2's subtree, branch 1's
 *     view must hide it.
 *
 * Nested branching:
 *   - Turn 2 may itself have multiple branches under turn 1 branch 2.
 *     Each turn-2 branch carries ``parent_branch_path = [(1, 2)]``.
 *     Switching turn 2 to a sibling must work without losing the
 *     turn-1 selection.
 */
import { describe, expect, it } from "vitest"

import { _replayEvents } from "./chat.js"

function makeEvents() {
  return [
    // Turn 1 / branch 1
    { type: "user_input", content: "hi", event_id: 1, turn_index: 1, branch_id: 1 },
    { type: "user_message", content: "hi", event_id: 2, turn_index: 1, branch_id: 1 },
    { type: "processing_start", event_id: 3, turn_index: 1, branch_id: 1 },
    {
      type: "text_chunk",
      content: "1a",
      chunk_seq: 0,
      event_id: 4,
      turn_index: 1,
      branch_id: 1,
    },
    { type: "processing_end", event_id: 5, turn_index: 1, branch_id: 1 },
    // Turn 1 / branch 2 (regen — mirrors user content)
    { type: "user_input", content: "hi", event_id: 6, turn_index: 1, branch_id: 2 },
    { type: "user_message", content: "hi", event_id: 7, turn_index: 1, branch_id: 2 },
    { type: "processing_start", event_id: 8, turn_index: 1, branch_id: 2 },
    {
      type: "text_chunk",
      content: "2a",
      chunk_seq: 0,
      event_id: 9,
      turn_index: 1,
      branch_id: 2,
    },
    { type: "processing_end", event_id: 10, turn_index: 1, branch_id: 2 },
    // Turn 2 / branch 1 — created under turn 1 branch 2's subtree.
    {
      type: "user_input",
      content: "next",
      event_id: 11,
      turn_index: 2,
      branch_id: 1,
      parent_branch_path: [[1, 2]],
    },
    {
      type: "user_message",
      content: "next",
      event_id: 12,
      turn_index: 2,
      branch_id: 1,
      parent_branch_path: [[1, 2]],
    },
    {
      type: "processing_start",
      event_id: 13,
      turn_index: 2,
      branch_id: 1,
      parent_branch_path: [[1, 2]],
    },
    {
      type: "text_chunk",
      content: "next-a",
      chunk_seq: 0,
      event_id: 14,
      turn_index: 2,
      branch_id: 1,
      parent_branch_path: [[1, 2]],
    },
    {
      type: "processing_end",
      event_id: 15,
      turn_index: 2,
      branch_id: 1,
      parent_branch_path: [[1, 2]],
    },
  ]
}

describe("chat store — duplicate backend-event compatibility", () => {
  it("collapses adjacent duplicate chunks and tool events during replay", () => {
    const events = [
      { type: "user_input", content: "why?", event_id: 1, turn_index: 1, branch_id: 1 },
      { type: "user_message", content: "why?", event_id: 2, turn_index: 1, branch_id: 1 },
      {
        type: "text_chunk",
        content: "Root",
        chunk_seq: 0,
        event_id: 3,
        ts: 1,
        turn_index: 1,
        branch_id: 1,
      },
      {
        type: "text_chunk",
        content: "Root",
        chunk_seq: 0,
        event_id: 4,
        ts: 2,
        turn_index: 1,
        branch_id: 1,
      },
      {
        type: "text_chunk",
        content: " cause",
        chunk_seq: 1,
        event_id: 5,
        ts: 3,
        turn_index: 1,
        branch_id: 1,
      },
      {
        type: "text_chunk",
        content: " cause",
        chunk_seq: 1,
        event_id: 6,
        ts: 4,
        turn_index: 1,
        branch_id: 1,
      },
      {
        type: "tool_call",
        name: "read",
        call_id: "job_1",
        args: { path: "a.txt" },
        event_id: 7,
        ts: 5,
        turn_index: 1,
        branch_id: 1,
      },
      {
        type: "tool_call",
        name: "read",
        call_id: "job_1",
        args: { path: "a.txt" },
        event_id: 8,
        ts: 6,
        turn_index: 1,
        branch_id: 1,
      },
    ]

    const { messages, pendingJobs } = _replayEvents([], events)
    const assistantText = messages
      .filter((m) => m.role === "assistant")
      .map((m) => (m.parts || []).map((p) => p.content).join(""))
      .join("")
    expect(assistantText).toBe("Root cause")
    expect(Object.keys(pendingJobs)).toEqual(["job_1"])
  })
})

describe("chat store — parent branch path compatibility", () => {
  const parentPathEvents = (parentBranchPath) => {
    const child = {
      type: "user_input",
      content: "child",
      event_id: 3,
      turn_index: 2,
      branch_id: 1,
    }
    if (parentBranchPath !== undefined) child.parent_branch_path = parentBranchPath
    return [
      { type: "user_input", content: "one", event_id: 1, turn_index: 1, branch_id: 1 },
      { type: "user_input", content: "two", event_id: 2, turn_index: 1, branch_id: 2 },
      child,
    ]
  }

  it("treats an explicit empty parent path as authoritative", () => {
    const { messages } = _replayEvents([], parentPathEvents([]), { 1: 1 })
    expect(
      messages.filter((message) => message.role === "user").map((message) => message.content),
    ).toEqual(["one", "child"])
  })

  it.each([undefined, null])(
    "derives the legacy parent path when the field is %s",
    (parentBranchPath) => {
      const { messages } = _replayEvents([], parentPathEvents(parentBranchPath), { 1: 1 })
      expect(
        messages.filter((message) => message.role === "user").map((message) => message.content),
      ).toEqual(["one"])
    },
  )
})

describe("chat store — branch-switch keeps consistent follow-ups", () => {
  it("default view shows turn 1 branch 2 + follow-up turn 2", () => {
    const { messages } = _replayEvents([], makeEvents())
    const userMsgs = messages.filter((m) => m.role === "user")
    const assistantMsgs = messages.filter((m) => m.role === "assistant")
    expect(userMsgs.map((m) => m.content)).toEqual(["hi", "next"])
    const allText = assistantMsgs
      .map((m) => (m.parts || []).map((p) => p.content).join(""))
      .join("|")
    expect(allText).toContain("2a")
    expect(allText).toContain("next-a")
  })

  it("switching turn 1 → branch 1 hides follow-ups made under branch 2's subtree", () => {
    const { messages } = _replayEvents([], makeEvents(), { 1: 1 })
    const userMsgs = messages.filter((m) => m.role === "user")
    const assistantMsgs = messages.filter((m) => m.role === "assistant")
    // Branch 1 of turn 1 has no follow-up: only [hi, 1a] should render.
    expect(userMsgs.map((m) => m.content)).toEqual(["hi"])
    const allText = assistantMsgs
      .map((m) => (m.parts || []).map((p) => p.content).join(""))
      .join("|")
    expect(allText).toContain("1a")
    expect(allText).not.toContain("next-a")
  })

  it("switching turn 1 → branch 2 keeps the follow-up turn 2", () => {
    const { messages } = _replayEvents([], makeEvents(), { 1: 2 })
    const userMsgs = messages.filter((m) => m.role === "user")
    const assistantMsgs = messages.filter((m) => m.role === "assistant")
    expect(userMsgs.map((m) => m.content)).toEqual(["hi", "next"])
    const allText = assistantMsgs
      .map((m) => (m.parts || []).map((p) => p.content).join(""))
      .join("|")
    expect(allText).toContain("2a")
    expect(allText).toContain("next-a")
    expect(allText).not.toContain("1a")
  })

  it("every replayed message carries its turnIndex even on single-branch turns", () => {
    // Regression: the ChatMessage retry button reads `msg.turnIndex` to
    // tell the backend which turn to regenerate. The nav-attach helpers
    // used to early-return on single-branch turns, leaving turnIndex
    // undefined → the retry click silently fell through to the
    // conversation tail no matter which message the user clicked.
    const events = [
      { type: "user_input", content: "u1", event_id: 1, turn_index: 1, branch_id: 1 },
      { type: "user_message", content: "u1", event_id: 2, turn_index: 1, branch_id: 1 },
      { type: "text_chunk", content: "a1", event_id: 3, turn_index: 1, branch_id: 1 },
      { type: "processing_end", event_id: 4, turn_index: 1, branch_id: 1 },
      { type: "user_input", content: "u2", event_id: 5, turn_index: 2, branch_id: 1 },
      { type: "user_message", content: "u2", event_id: 6, turn_index: 2, branch_id: 1 },
      { type: "text_chunk", content: "a2", event_id: 7, turn_index: 2, branch_id: 1 },
      { type: "processing_end", event_id: 8, turn_index: 2, branch_id: 1 },
    ]
    const { messages } = _replayEvents([], events)
    // Expect [u1, a1, u2, a2] with turnIndex = [1, 1, 2, 2].
    const turns = messages.map((m) => m.turnIndex)
    expect(turns).toEqual([1, 1, 2, 2])
  })

  it("every replayed assistant message carries the branch its turn ended on", () => {
    const events = [
      { type: "user_message", content: "u1", event_id: 1, turn_index: 1, branch_id: 1 },
      { type: "text_chunk", content: "a1", event_id: 2, turn_index: 1, branch_id: 1 },
      { type: "processing_end", event_id: 3, turn_index: 1, branch_id: 1 },
      { type: "text_chunk", content: "a1b", event_id: 4, turn_index: 1, branch_id: 2 },
      { type: "processing_end", event_id: 5, turn_index: 1, branch_id: 2 },
      {
        type: "user_message",
        content: "u2",
        event_id: 6,
        turn_index: 2,
        branch_id: 1,
        parent_branch_path: [[1, 2]],
      },
      {
        type: "text_chunk",
        content: "a2",
        event_id: 7,
        turn_index: 2,
        branch_id: 1,
        parent_branch_path: [[1, 2]],
      },
      {
        type: "processing_end",
        event_id: 8,
        turn_index: 2,
        branch_id: 1,
        parent_branch_path: [[1, 2]],
      },
    ]
    const { messages } = _replayEvents([], events)
    const assistants = messages.filter((m) => m.role === "assistant")
    expect(assistants.map((m) => [m.turnIndex, m.branchId])).toEqual([
      [1, 2],
      [2, 1],
    ])
  })
})

describe("chat store — regen vs edit navigator placement", () => {
  function regenOnly() {
    // Turn 1 user said "hi"; regen produced two assistant alternatives.
    // Turn 2 follows on branch 2.
    return [
      { type: "user_input", content: "hi", event_id: 1, turn_index: 1, branch_id: 1 },
      { type: "user_message", content: "hi", event_id: 2, turn_index: 1, branch_id: 1 },
      {
        type: "text_chunk",
        content: "a1",
        chunk_seq: 0,
        event_id: 3,
        turn_index: 1,
        branch_id: 1,
      },
      { type: "processing_end", event_id: 4, turn_index: 1, branch_id: 1 },
      // Regen — same user content (mirrored).
      { type: "user_input", content: "hi", event_id: 5, turn_index: 1, branch_id: 2 },
      { type: "user_message", content: "hi", event_id: 6, turn_index: 1, branch_id: 2 },
      {
        type: "text_chunk",
        content: "a2",
        chunk_seq: 0,
        event_id: 7,
        turn_index: 1,
        branch_id: 2,
      },
      { type: "processing_end", event_id: 8, turn_index: 1, branch_id: 2 },
      // Turn 2 follow-up under branch 2.
      {
        type: "user_input",
        content: "next",
        event_id: 9,
        turn_index: 2,
        branch_id: 1,
        parent_branch_path: [[1, 2]],
      },
      {
        type: "user_message",
        content: "next",
        event_id: 10,
        turn_index: 2,
        branch_id: 1,
        parent_branch_path: [[1, 2]],
      },
      {
        type: "text_chunk",
        content: "n-a",
        chunk_seq: 0,
        event_id: 11,
        turn_index: 2,
        branch_id: 1,
        parent_branch_path: [[1, 2]],
      },
      {
        type: "processing_end",
        event_id: 12,
        turn_index: 2,
        branch_id: 1,
        parent_branch_path: [[1, 2]],
      },
    ]
  }

  it("regen-only branches put navigator on ASSISTANT, not user", () => {
    const { messages } = _replayEvents([], regenOnly())
    const u1 = messages.find((m) => m.role === "user" && m.content === "hi")
    const a1 = messages.find(
      (m) =>
        m.role === "assistant" &&
        (m.parts || []).some((p) => p.type === "text" && /a[12]/.test(p.content)),
    )
    // u1 must NOT carry branch metadata — there's only one user-side
    // (regen mirrored the content).
    expect(u1?.branches).toBeFalsy()
    expect(u1?.branchAnchor).toBeFalsy()
    // The assistant DOES carry the navigator since the divergence is
    // there.
    expect(a1?.branches).toEqual([1, 2])
    expect(a1?.branchAnchor).toBe("assistant")
  })

  it("regen does NOT propagate <1/2> onto follow-up turns", () => {
    const { messages } = _replayEvents([], regenOnly())
    const u2 = messages.find((m) => m.role === "user" && m.content === "next")
    expect(u2?.branches).toBeFalsy()
    const a2 = messages.find(
      (m) =>
        m.role === "assistant" &&
        (m.parts || []).some((p) => p.type === "text" && p.content === "n-a"),
    )
    expect(a2?.branches).toBeFalsy()
  })

  function editOnly() {
    // Turn 1 was edited from "hi" to "hello"; assistant for each
    // user version is just one (no regen).
    return [
      { type: "user_input", content: "hi", event_id: 1, turn_index: 1, branch_id: 1 },
      { type: "user_message", content: "hi", event_id: 2, turn_index: 1, branch_id: 1 },
      {
        type: "text_chunk",
        content: "a1",
        chunk_seq: 0,
        event_id: 3,
        turn_index: 1,
        branch_id: 1,
      },
      { type: "processing_end", event_id: 4, turn_index: 1, branch_id: 1 },
      // Edit: different user content.
      { type: "user_input", content: "hello", event_id: 5, turn_index: 1, branch_id: 2 },
      { type: "user_message", content: "hello", event_id: 6, turn_index: 1, branch_id: 2 },
      {
        type: "text_chunk",
        content: "a2",
        chunk_seq: 0,
        event_id: 7,
        turn_index: 1,
        branch_id: 2,
      },
      { type: "processing_end", event_id: 8, turn_index: 1, branch_id: 2 },
    ]
  }

  it("edit-only branches put navigator on USER, not assistant", () => {
    const { messages } = _replayEvents([], editOnly())
    const u = messages.find((m) => m.role === "user")
    const a = messages.find((m) => m.role === "assistant")
    // The user-side has TWO alternatives (different content).
    expect(u?.branches).toEqual([1, 2])
    expect(u?.branchAnchor).toBe("user")
    // Assistant navigator does not appear — within the selected user
    // branch there is only one assistant.
    expect(a?.branches).toBeFalsy()
  })

  function editPlusRegenMix() {
    // Branch 1: u="hi", a="a1"
    // Branch 2: u="hi", a="a2-regen"
    // Branch 3: u="hello", a="a3-edit"
    // Branch 4: u="hello", a="a4-regen-of-3"
    return [
      { type: "user_message", content: "hi", event_id: 1, turn_index: 1, branch_id: 1 },
      {
        type: "text_chunk",
        content: "a1",
        chunk_seq: 0,
        event_id: 2,
        turn_index: 1,
        branch_id: 1,
      },
      { type: "processing_end", event_id: 3, turn_index: 1, branch_id: 1 },
      { type: "user_message", content: "hi", event_id: 4, turn_index: 1, branch_id: 2 },
      {
        type: "text_chunk",
        content: "a2",
        chunk_seq: 0,
        event_id: 5,
        turn_index: 1,
        branch_id: 2,
      },
      { type: "processing_end", event_id: 6, turn_index: 1, branch_id: 2 },
      {
        type: "user_message",
        content: "hello",
        event_id: 7,
        turn_index: 1,
        branch_id: 3,
      },
      {
        type: "text_chunk",
        content: "a3",
        chunk_seq: 0,
        event_id: 8,
        turn_index: 1,
        branch_id: 3,
      },
      { type: "processing_end", event_id: 9, turn_index: 1, branch_id: 3 },
      {
        type: "user_message",
        content: "hello",
        event_id: 10,
        turn_index: 1,
        branch_id: 4,
      },
      {
        type: "text_chunk",
        content: "a4",
        chunk_seq: 0,
        event_id: 11,
        turn_index: 1,
        branch_id: 4,
      },
      { type: "processing_end", event_id: 12, turn_index: 1, branch_id: 4 },
    ]
  }

  it("mixed edit+regen exposes both navigators independently", () => {
    // Default: latest branch = 4 → user="hello", assistant="a4".
    const { messages } = _replayEvents([], editPlusRegenMix())
    const u = messages.find((m) => m.role === "user")
    const a = messages.find((m) => m.role === "assistant")
    // 2 distinct user contents → user navigator with 2 alternatives.
    expect(u?.branchAnchor).toBe("user")
    expect(u?.userGroupCount).toBe(2)
    // Within the selected user content "hello", 2 assistant branches.
    expect(a?.branchAnchor).toBe("assistant")
    expect(a?.assistantBranchCount).toBe(2)
  })
})

describe("chat store — nested branches", () => {
  function nestedEvents() {
    // Turn 1 has branches 1, 2.
    // Turn 2 has its own branches 1, 2 — both under turn 1 branch 2.
    return [
      // Turn 1 branch 1
      { type: "user_input", content: "hi", event_id: 1, turn_index: 1, branch_id: 1 },
      { type: "user_message", content: "hi", event_id: 2, turn_index: 1, branch_id: 1 },
      { type: "processing_start", event_id: 3, turn_index: 1, branch_id: 1 },
      {
        type: "text_chunk",
        content: "1a",
        chunk_seq: 0,
        event_id: 4,
        turn_index: 1,
        branch_id: 1,
      },
      { type: "processing_end", event_id: 5, turn_index: 1, branch_id: 1 },
      // Turn 1 branch 2
      { type: "user_input", content: "hi", event_id: 6, turn_index: 1, branch_id: 2 },
      { type: "user_message", content: "hi", event_id: 7, turn_index: 1, branch_id: 2 },
      { type: "processing_start", event_id: 8, turn_index: 1, branch_id: 2 },
      {
        type: "text_chunk",
        content: "2a",
        chunk_seq: 0,
        event_id: 9,
        turn_index: 1,
        branch_id: 2,
      },
      { type: "processing_end", event_id: 10, turn_index: 1, branch_id: 2 },
      // Turn 2 branch 1 — under turn 1 branch 2
      {
        type: "user_input",
        content: "n1",
        event_id: 11,
        turn_index: 2,
        branch_id: 1,
        parent_branch_path: [[1, 2]],
      },
      {
        type: "user_message",
        content: "n1",
        event_id: 12,
        turn_index: 2,
        branch_id: 1,
        parent_branch_path: [[1, 2]],
      },
      {
        type: "text_chunk",
        content: "n1-a",
        chunk_seq: 0,
        event_id: 13,
        turn_index: 2,
        branch_id: 1,
        parent_branch_path: [[1, 2]],
      },
      {
        type: "processing_end",
        event_id: 14,
        turn_index: 2,
        branch_id: 1,
        parent_branch_path: [[1, 2]],
      },
      // Turn 2 branch 2 — under turn 1 branch 2 (regen of turn 2)
      {
        type: "user_input",
        content: "n1",
        event_id: 15,
        turn_index: 2,
        branch_id: 2,
        parent_branch_path: [[1, 2]],
      },
      {
        type: "user_message",
        content: "n1",
        event_id: 16,
        turn_index: 2,
        branch_id: 2,
        parent_branch_path: [[1, 2]],
      },
      {
        type: "text_chunk",
        content: "n2-a",
        chunk_seq: 0,
        event_id: 17,
        turn_index: 2,
        branch_id: 2,
        parent_branch_path: [[1, 2]],
      },
      {
        type: "processing_end",
        event_id: 18,
        turn_index: 2,
        branch_id: 2,
        parent_branch_path: [[1, 2]],
      },
    ]
  }

  it("default view picks latest branch at every level", () => {
    const { messages } = _replayEvents([], nestedEvents())
    const text = messages
      .filter((m) => m.role === "assistant")
      .map((m) => (m.parts || []).map((p) => p.content).join(""))
      .join("|")
    expect(text).toContain("2a")
    expect(text).toContain("n2-a")
    expect(text).not.toContain("1a")
    expect(text).not.toContain("n1-a")
  })

  it("turn 2 branch 1 stays under the chosen turn 1 branch 2", () => {
    const { messages } = _replayEvents([], nestedEvents(), { 1: 2, 2: 1 })
    const text = messages
      .filter((m) => m.role === "assistant")
      .map((m) => (m.parts || []).map((p) => p.content).join(""))
      .join("|")
    expect(text).toContain("2a")
    expect(text).toContain("n1-a")
    expect(text).not.toContain("n2-a")
  })

  it("switching turn 1 → branch 1 hides the entire turn 2 subtree", () => {
    const { messages } = _replayEvents([], nestedEvents(), { 1: 1 })
    const text = messages
      .filter((m) => m.role === "assistant")
      .map((m) => (m.parts || []).map((p) => p.content).join(""))
      .join("|")
    expect(text).toContain("1a")
    expect(text).not.toContain("n1-a")
    expect(text).not.toContain("n2-a")
  })
})

describe("chat store — error branches keep the regen navigator", () => {
  function goodErrorGoodEvents({ errorShape = "processing_error", partial = false } = {}) {
    let id = 0
    const next = () => ++id
    const branch = (branchId, body) => [
      { type: "user_input", content: "hi", event_id: next(), turn_index: 1, branch_id: branchId },
      { type: "user_message", content: "hi", event_id: next(), turn_index: 1, branch_id: branchId },
      { type: "processing_start", event_id: next(), turn_index: 1, branch_id: branchId },
      ...body(branchId),
      { type: "processing_end", event_id: next(), turn_index: 1, branch_id: branchId },
    ]
    const errorEvent =
      errorShape === "activity"
        ? {
            type: "activity",
            activity_type: "processing_error",
            error_type: "APIError",
            error: "boom",
          }
        : { type: "processing_error", error_type: "APIError", error: "boom" }
    const textEvent = (content, branchId) => ({
      type: "text_chunk",
      content,
      chunk_seq: 0,
      event_id: next(),
      turn_index: 1,
      branch_id: branchId,
    })
    return [
      ...branch(1, (b) => [textEvent("good1", b)]),
      ...branch(2, (b) => [
        ...(partial ? [textEvent("partial", b)] : []),
        { ...errorEvent, event_id: next(), turn_index: 1, branch_id: b },
      ]),
      ...branch(3, (b) => [textEvent("good3", b)]),
    ]
  }

  it.each(["processing_error", "activity"])(
    "selecting the error regen branch attaches the navigator to the error row (%s)",
    (errorShape) => {
      const { messages } = _replayEvents([], goodErrorGoodEvents({ errorShape }), { 1: 2 })
      const error = messages.find((m) => m.role === "error")
      expect(error).toBeTruthy()
      expect(error.turnIndex).toBe(1)
      expect(error.branchId).toBe(2)
      expect(error.branchAnchor).toBe("assistant")
      expect(error.assistantBranchCount).toBe(3)
      expect(error.currentAssistantIdx).toBe(1)
      expect(error.assistantBranches).toEqual([1, 2, 3])
      expect(error.branches).toEqual([1, 2, 3])
      expect(error.currentBranch).toBe(2)
      expect(error.latestBranch).toBe(3)
      const assistant = messages.find((m) => m.role === "assistant")
      expect(assistant?.branchAnchor).toBeFalsy()
    },
  )

  it("keeps a partial assistant output's navigator off the error row", () => {
    const { messages } = _replayEvents([], goodErrorGoodEvents({ partial: true }), { 1: 2 })
    const assistant = messages.find((m) => m.role === "assistant")
    expect(assistant?.branchAnchor).toBe("assistant")
    expect(assistant?.assistantBranchCount).toBe(3)
    expect(assistant?.currentAssistantIdx).toBe(1)
    expect((assistant?.parts || []).map((p) => p.content).join("")).toBe("partial")
    const error = messages.find((m) => m.role === "error")
    expect(error?.branchAnchor).toBeFalsy()
    expect(error?.assistantBranchCount).toBeUndefined()
    expect(error?.currentAssistantIdx).toBeUndefined()
  })

  it("does not shift later branch metadata when compact_replace hides an earlier regen turn", () => {
    let eventId = 0
    const events = []
    const push = (evt) => events.push({ ...evt, event_id: ++eventId })
    const turn = (turnIndex, branchId, content, text, { error = false } = {}) => {
      push({ type: "user_input", content, turn_index: turnIndex, branch_id: branchId })
      push({ type: "user_message", content, turn_index: turnIndex, branch_id: branchId })
      push({ type: "processing_start", turn_index: turnIndex, branch_id: branchId })
      push({
        type: "text_chunk",
        content: text,
        chunk_seq: 0,
        turn_index: turnIndex,
        branch_id: branchId,
      })
      if (error) {
        push({
          type: "processing_error",
          error_type: "APIError",
          error: "boom",
          turn_index: turnIndex,
          branch_id: branchId,
        })
      }
      push({ type: "processing_end", turn_index: turnIndex, branch_id: branchId })
    }
    turn(1, 1, "old", "old1")
    turn(1, 2, "old", "old2")
    push({
      type: "compact_replace",
      round: 1,
      summary_text: "summary",
      messages_compacted: 4,
      replaced_from_event_id: 1,
      replaced_to_event_id: eventId,
    })
    turn(2, 1, "hi", "good1")
    turn(2, 2, "hi", "partial", { error: true })
    turn(2, 3, "hi", "good3")

    const { messages } = _replayEvents([], events, { 2: 2 })
    const user = messages.find((m) => m.role === "user")
    expect(user?.content).toBe("hi")
    expect(user?.turnIndex).toBe(2)
    const assistants = messages.filter((m) => m.role === "assistant")
    expect(assistants).toHaveLength(1)
    expect(assistants[0].turnIndex).toBe(2)
    expect(assistants[0].branchId).toBe(2)
    expect(assistants[0].branchAnchor).toBe("assistant")
    expect(assistants[0].assistantBranchCount).toBe(3)
    expect(assistants[0].currentAssistantIdx).toBe(1)
    expect(assistants[0].assistantBranches).toEqual([1, 2, 3])
    const error = messages.find((m) => m.role === "error")
    expect(error?.turnIndex).toBe(2)
    expect(error?.branchId).toBe(2)
    expect(error?.branchAnchor).toBeFalsy()
    expect(error?.assistantBranchCount).toBeUndefined()
    expect(messages.filter((m) => m.branchAnchor === "assistant")).toHaveLength(1)
  })
})

describe("startup output between user turns", () => {
  function startupEvents() {
    let eventId = 0
    const events = []
    const push = (evt) => events.push({ ...evt, event_id: ++eventId })
    const cycle = (text, place = {}) => {
      push({ type: "processing_start", ...place })
      if (text) push({ type: "text_chunk", content: text, chunk_seq: 0, ...place })
      push({ type: "processing_end", ...place })
    }
    const turn = (turnIndex, branchId, content, text) => {
      const place = { turn_index: turnIndex, branch_id: branchId }
      push({ type: "user_input", content, ...place })
      push({ type: "user_message", content, ...place })
      cycle(text, place)
    }
    return { events, cycle, turn, push }
  }

  const rows = (messages) =>
    messages.map((m) => [
      m.role === "user" ? m.content : (m.parts || []).map((p) => p.content).join(""),
      m.turnIndex,
      m.branchId,
    ])

  it("leaves the turn of every later reply alone", () => {
    const { events, cycle, turn } = startupEvents()
    cycle("boot")
    turn(1, 1, "u1", "a1")
    cycle("boot again")
    turn(2, 1, "u2", "a2")
    cycle("")
    turn(3, 1, "u3", "a3")
    const { messages } = _replayEvents([], events)
    expect(rows(messages).filter(([text]) => text)).toEqual([
      ["boot", undefined, undefined],
      ["u1", 1, undefined],
      ["a1", 1, 1],
      ["boot again", undefined, undefined],
      ["u2", 2, undefined],
      ["a2", 2, 1],
      ["u3", 3, undefined],
      ["a3", 3, 1],
    ])
  })

  it("is on no branch, so it stays in view whichever reply is selected", () => {
    const { events, cycle, turn } = startupEvents()
    turn(1, 1, "u1", "first")
    cycle("boot")
    turn(1, 2, "u1", "second")
    for (const [branch, text] of [
      [1, "first"],
      [2, "second"],
    ]) {
      const { messages } = _replayEvents([], events, { 1: branch })
      const replies = messages.filter((m) => m.role === "assistant")
      const reply = replies.find((m) => m.parts[0].content === text)
      const boot = replies.find((m) => m.parts[0].content === "boot")
      expect(replies).toHaveLength(2)
      expect([reply.turnIndex, reply.branchId]).toEqual([1, branch])
      expect(reply.assistantBranches).toEqual([1, 2])
      expect(boot.turnIndex).toBeUndefined()
      expect(boot.branchAnchor).toBeUndefined()
    }
  })

  function wakeAfterBranchEvents() {
    const { events, cycle, turn } = startupEvents()
    cycle("boot")
    turn(1, 1, "u1", "first")
    cycle("wake")
    turn(1, 2, "u1", "second")
    return events
  }

  const texts = (messages) =>
    rows(messages)
      .filter(([text]) => text)
      .map(([text]) => text)

  it("places wake output after the selected branch answer", () => {
    const events = wakeAfterBranchEvents()
    for (const [branch, answer] of [
      [1, "first"],
      [2, "second"],
    ]) {
      const { messages } = _replayEvents([], events, { 1: branch })
      expect(texts(messages)).toEqual(["boot", "u1", answer, "wake"])
      const wake = messages.find((m) => m.role === "assistant" && m.parts?.[0]?.content === "wake")
      expect([wake?.turnIndex, wake?.branchId, wake?.branchAnchor]).toEqual([
        undefined,
        undefined,
        undefined,
      ])
    }
  })

  it("keeps the wake output after the selected answer on a second replay", () => {
    const events = wakeAfterBranchEvents()
    for (let pass = 0; pass < 2; pass++) {
      const { messages } = _replayEvents([], events, { 1: 2 })
      expect(texts(messages)).toEqual(["boot", "u1", "second", "wake"])
    }
  })

  it("does not move untagged output between turns after the next turn", () => {
    const { events, cycle, turn } = startupEvents()
    cycle("boot")
    turn(1, 1, "u1", "first")
    cycle("wake")
    turn(1, 2, "u1", "second")
    cycle("between")
    turn(2, 1, "u2", "third")
    const { messages } = _replayEvents([], events, { 1: 2 })
    const order = texts(messages)
    expect(order).toEqual(["boot", "u1", "second", "wake", "between", "u2", "third"])
    expect(order.indexOf("between")).toBeLessThan(order.indexOf("u2"))
  })

  const labels = (messages) =>
    messages
      .map((m) => {
        if (m.role === "user") return m.content
        if (m.role === "assistant") return (m.parts || []).map((p) => p.content).join("")
        return m.role === "bg_result" ? m.label : m.role
      })
      .filter(Boolean)

  it("keeps an untagged notice before later untagged output without branches", () => {
    const { events, cycle, turn, push } = startupEvents()
    cycle("boot")
    turn(1, 1, "u1", "answer1")
    push({ type: "background_result", label: "job done" })
    cycle("wake")
    const { messages } = _replayEvents([], events)
    expect(labels(messages)).toEqual(["boot", "u1", "answer1", "job done", "wake"])
  })

  it("moves a trailing notice together with the wake output in branch 2", () => {
    const { events, cycle, turn, push } = startupEvents()
    cycle("boot")
    turn(1, 1, "u1", "first")
    cycle("wake")
    push({ type: "background_result", label: "job done" })
    turn(1, 2, "u1", "second")
    const { messages } = _replayEvents([], events, { 1: 2 })
    expect(labels(messages)).toEqual(["boot", "u1", "second", "wake", "job done"])
  })
})

describe("chat store — sessions recorded before per-event turn stamps", () => {
  it("leaves untagged sessions without turn ids", () => {
    const events = [
      { type: "user_message", content: "hi", event_id: 1 },
      { type: "processing_start", event_id: 2 },
      { type: "text_chunk", content: "reply", chunk_seq: 0, event_id: 3 },
      { type: "processing_end", event_id: 4 },
    ]
    const { messages } = _replayEvents([], events)
    const assistant = messages.find((m) => m.role === "assistant")
    expect(assistant?.turnIndex).toBeUndefined()
    expect(assistant?.branchId).toBeUndefined()
    expect(assistant?.branchAnchor).toBeUndefined()
  })

  it("keeps the turn of a row opened without processing_start", () => {
    const events = [
      { type: "user_message", content: "hi", event_id: 1, turn_index: 1, branch_id: 1 },
      {
        type: "text_chunk",
        content: "reply",
        chunk_seq: 0,
        event_id: 2,
        turn_index: 1,
        branch_id: 1,
      },
      {
        type: "text_chunk",
        content: " more",
        chunk_seq: 1,
        event_id: 3,
        turn_index: 1,
        branch_id: 1,
      },
    ]
    const { messages } = _replayEvents([], events)
    const assistant = messages.find((m) => m.role === "assistant")
    expect([assistant?.turnIndex, assistant?.branchId]).toEqual([1, 1])
    expect((assistant?.parts || []).map((p) => p.content).join("")).toBe("reply more")
  })
})
