/** What a call of a tool or a sub-agent looks like, live and drawn from the record. */

import { describe, expect, it } from "vitest"
import { computed, isReactive } from "vue"

import { _replayEvents } from "@/features/chat/store/chat"
import { openChat, useFreshChat } from "../openChat"

useFreshChat()

const assistant = () => ({ messagesByTab: { main: [{ id: "m1", role: "assistant", parts: [] }] } })
const act = (chat, activity_type, fields) =>
  chat._handleActivity("main", { activity_type, ...fields })
const part = (chat, name, job) => chat._findToolPart("main", chat.messagesByTab.main, name, job)

/** The call `job` as the record tells it: begun, and ended when `result` is given. */
function replayed(kind, result) {
  const [call, id] = kind === "tool" ? ["tool_call", "call_id"] : ["subagent_call", "job_id"]
  const events = [{ type: "processing_start" }, { type: call, name: "x", [id]: "job", args: {} }]
  if (result) events.push({ type: `${kind}_result`, name: "x", [id]: "job", ...result })
  const { messages, pendingJobs } = _replayEvents([], [...events, { type: "processing_end" }])
  return { ...messages[0].parts[0], waits: "job" in pendingJobs }
}

/** The same call as the frames tell it. */
function heard(kind, result) {
  const chat = openChat(assistant())
  act(chat, `${kind}_start`, { name: "x", job_id: "job", args: {} })
  if (result)
    act(chat, `${kind}_${result.error ? "error" : "done"}`, { name: "x", job_id: "job", ...result })
  return { ...part(chat, "x", "job"), waits: "job" in chat.runningJobs }
}

const STOPPED = { error: "Stopped by hand.", interrupted: true, final_state: "interrupted" }
describe("a call, live and from the record", () => {
  it.each([
    ["a tool that was stopped", "tool", STOPPED, { status: "interrupted" }],
    [
      "a tool that never began",
      "tool",
      { error: "No.", final_state: "not_started" },
      { notStarted: true },
    ],
    [
      "a tool that failed",
      "tool",
      { error: "No.", final_state: "error" },
      { status: "error", notStarted: undefined },
    ],
    [
      "a sub-agent that is done",
      "subagent",
      { output: "3 found" },
      { status: "done", result: "3 found" },
    ],
    ["a sub-agent that was stopped", "subagent", STOPPED, { status: "interrupted" }],
    [
      "a sub-agent that KT closed when it started again",
      "subagent",
      { ...STOPPED, output: "", _synthetic_resume: true },
      { status: "interrupted" },
    ],
    // It may outlive its turn: only the server knows whether it still runs.
    ["a sub-agent without an end", "subagent", null, { status: "running", waits: true }],
  ])("%s", (_what, kind, result, shown) => {
    for (const one of [heard(kind, result), replayed(kind, result)])
      expect({ notStarted: undefined, ...one }).toMatchObject({ kind, waits: false, ...shown })
  })
})

const PREVIEW = { kind: "write", file_path: "/repo/foo.py", content: "x=1\n", truncated: false }
const ARTIFACTS = [{ kind: "image", relative_path: "a/1.jpeg", url: "/api/a/1.jpeg" }]
it.each([
  ["the file it wrote", { canvas_preview: PREVIEW }, { canvas_preview: PREVIEW }],
  ["what it made", { tool_metadata: { artifacts: ARTIFACTS } }, { artifacts: ARTIFACTS }],
])("a call brings %s along, live and from the record", (_what, told, meta) => {
  const result = { output: "ok", ...told }
  for (const one of [heard("tool", result), replayed("tool", result)]) {
    expect(one.status).toBe("done")
    expect(one.resultMeta).toMatchObject(meta)
  }
})

it("the record says how much of a long result was left out", () => {
  const output_meta = { truncated: true, omitted_text_bytes: 1234 }
  expect(replayed("tool", { output: "trimmed", output_meta }).resultMeta).toEqual(output_meta)
})

it.each([
  ["text output", "3 passed\n1 failed", "Error: exit 2\n3 passed\n1 failed"],
  ["no output", "", "exit 2"],
  ["output that says it already", "[bash] FAILED: exit 2", "[bash] FAILED: exit 2"],
  [
    "output in parts",
    [{ type: "text", text: "1 failed" }],
    [
      { type: "text", text: "Error: exit 2" },
      { type: "text", text: "1 failed" },
    ],
  ],
])("a failed tool shows its error with %s, live and from history", (_case, output, shown) => {
  const chat = openChat(assistant())
  const failed = { name: "x", job_id: "job", error: "exit 2" }
  act(chat, "tool_error", { ...failed, result: output })
  expect(part(chat, "x", "job")).toMatchObject({ status: "error", result: shown })
  if (typeof output === "string") {
    act(chat, "tool_error", { ...failed, job_id: "job_2", output })
    expect(part(chat, "x", "job_2").result).toEqual(shown)
  }
  expect(replayed("tool", { error: "exit 2", output })).toMatchObject({
    status: "error",
    result: shown,
  })
  // Records of older versions keep what was said live.
  const live = (activity_type, more) => ({ type: "activity", activity_type, ...failed, ...more })
  const { messages } = _replayEvents(
    [],
    [
      { type: "processing_start" },
      live("tool_start", { error: undefined }),
      live("tool_error", { result: output }),
    ],
  )
  expect(messages[0].parts[0].result).toEqual(shown)
})

describe("a call as it goes on", () => {
  it("changes the very part that is on the screen, and is no longer counted after a stop", () => {
    const chat = openChat(assistant())
    for (const job_id of ["a", "b"]) act(chat, "tool_start", { name: "x", job_id, args: {} })
    const [drawn, other] = chat.messagesByTab.main.at(-1).parts
    expect(isReactive(drawn)).toBe(true)
    const status = computed(() => drawn.status)
    expect(status.value).toBe("running")
    expect(chat.runningJobCountForTab("main")).toBe(2)
    // A job of this tab lights nothing on another one.
    expect(chat.runningJobCountForTab("bob")).toBe(0)
    act(chat, "tool_done", { name: "x", job_id: "a", output: "ok" })
    act(chat, "tool_error", { name: "x", job_id: "b", ...STOPPED, result: STOPPED.error })
    expect(status.value).toBe("done")
    expect(other).toMatchObject({ status: "interrupted", result: STOPPED.error })
    expect(chat.hasRunningJobs).toBe(false)
  })

  it("keeps its card when it goes to the background, and its result comes with a line of its own", () => {
    const chat = openChat()
    const job = { name: "bash", job_id: "p1" }
    act(chat, "tool_start", { ...job, args: {} })
    act(chat, "task_promoted", { job_id: "p1" })
    expect(part(chat, "bash", "p1").status).toBe("running")
    expect(chat.runningJobs.p1.promotable).toBe(false)
    act(chat, "tool_done", { ...job, result: "final output" })
    act(chat, "background_result", { job_id: "p1", kind: "tool", label: "bash[p1]" })
    expect(part(chat, "bash", "p1")).toMatchObject({ status: "done", result: "final output" })
    expect(chat.runningJobCountForTab("main")).toBe(0)
    expect(chat.messagesByTab.main.at(-1)).toMatchObject({ role: "bg_result", jobId: "p1" })
  })

  it("groups the results from the background by tool, live and from the record", () => {
    const chat = openChat()
    const labels = ["bash[6ebd80]", "read[fbce44]", "read[0e88b3]"]
    act(chat, "background_result", { job_id: "b", kind: "mixed", labels })
    // A record written before `labels` was stored has only the joined label.
    const stored = {
      type: "background_result",
      job_id: "b",
      kind: "mixed",
      label: labels.join(", "),
    }
    const { messages } = _replayEvents([], [{ type: "user_input", content: "go" }, stored])
    for (const row of [chat.messagesByTab.main[0], messages[1]])
      expect(row).toMatchObject({
        role: "bg_result",
        kind: "mixed",
        groups: [
          { name: "read", count: 2 },
          { name: "bash", count: 1 },
        ],
      })
  })
})

describe("a sub-agent", () => {
  it("gives each of its calls its own result, live and from the record", () => {
    const steps = [
      ["tool_start", "c1", "a.py"],
      ["tool_start", "c2", "b.py"],
      ["tool_done", "c2", "found in b"],
      ["tool_error", "c1", "no such file"],
    ]
    const worker = { subagent: "explore", job_id: "agent_1" }
    const step = ([activity, call, detail]) => ({ activity, call, detail })
    const { messages } = _replayEvents(
      [],
      [
        { type: "processing_start" },
        { type: "tool_call", name: "read", call_id: "own", args: {} },
        { type: "tool_result", name: "read", call_id: "own", output: "of the creature" },
        { type: "subagent_call", name: "explore", job_id: "agent_1", task: "look" },
        // The last one is the end of a call whose start is not here.
        ...[...steps, ["tool_done", "c0", "earlier"]].map((one) => ({
          ...{ type: "subagent_tool", tool_name: "read", ...worker },
          ...step(one),
        })),
      ],
    )
    const chat = openChat(assistant())
    act(chat, "subagent_start", { name: "explore", ...worker })
    for (const [activity, call, detail] of steps)
      act(chat, `subagent_${activity}`, { name: "read", tool: "read", ...worker, call, detail })
    for (const { children } of [messages[0].parts[1], part(chat, "explore", "agent_1")])
      expect(children.map((c) => [c.args.info, c.status, c.result])).toEqual([
        ["a.py", "error", expect.stringContaining("no such file")],
        ["b.py", "done", "found in b"],
      ])
    expect(messages[0].parts[0].result).toBe("of the creature")
  })

  it("names its model, also when only its end was heard", () => {
    const chat = openChat(assistant())
    const model = { llm_name: "a/worker@reasoning=high", model: "actual" }
    act(chat, "subagent_start", { name: "explore", job_id: "j1", ...model })
    act(chat, "subagent_error", { name: "reviewer", job_id: "j2", error: "failed", ...model })
    expect(part(chat, "explore", "j1")).toMatchObject(model)
    expect(part(chat, "reviewer", "j2")).toMatchObject(model)
  })
})

describe("how long a call has run", () => {
  const since = Math.floor(Date.now() / 1000) - 75

  it("is counted from its start in the record, not from the moment it is drawn", () => {
    const call = { type: "subagent_call", name: "x", job_id: "job", ts: since }
    const { messages, pendingJobs } = _replayEvents([], [{ type: "processing_start" }, call])
    expect(pendingJobs.job.startedAt).toBe(since * 1000)
    expect(messages[0].parts[0].startedAt).toBe(since * 1000)
  })

  it("goes on from the earliest start known, on a card that is drawn as running again", () => {
    const card = { type: "tool", jobId: "old", name: "x", kind: "tool", status: "interrupted" }
    const chat = openChat({
      messagesByTab: { main: [{ id: "m1", role: "assistant", parts: [card] }] },
    })
    chat.runningJobs = { live: { name: "y", type: "subagent", startedAt: since } }
    const jobs = {
      old: { name: "x", type: "tool", startedAt: 123 },
      live: { name: "y", type: "subagent", startedAt: Date.now() },
    }
    chat._restoreRunningState("main", jobs, true)
    expect(chat.processingByTab.main).toBe(true)
    expect(chat.messagesByTab.main[0].parts[0]).toMatchObject({ status: "running", startedAt: 123 })
    expect(chat.runningJobs.live.startedAt).toBe(since)
  })
})
