/** An edit or a new answer: shown at once on a branch of its own, then confirmed or taken back. */

import { beforeEach, describe, expect, it, vi } from "vitest"

import { _replayEvents } from "@/features/chat/store/chat"
import { agentAPI, terrariumAPI } from "@/platform/api/api"
import { answerHistory, listen, openChat, turn, useFreshChat, words } from "../openChat"

useFreshChat()

const OLD = turn(1, "A", "old-to-A")
const NEW = {
  edit: turn(5, "A-edit", "new-to-A", { branch_id: 2 }),
  regenerate: turn(5, "A", "new-to-A", { branch_id: 2 }),
}
const refused = (status, more) =>
  Object.assign(new Error("refused"), { response: { status }, ...more })
const lost = (more) => Object.assign(new Error("no answer"), more)

let chat
beforeEach(() => {
  chat = openChat()
  listen(chat)
  show(OLD)
})
function show(events) {
  chat.eventsByTab = { main: [...events] }
  chat.messagesByTab = { main: _replayEvents([], events).messages }
}
const shown = () => words(chat.messagesByTab.main)
const branches = () =>
  _replayEvents([], chat.eventsByTab.main, chat.branchViewByTab.main).branchMeta.byTurn.get(1)
    .branches

describe.each([
  ["edit", "editMessage", () => chat.editMessage(0, "A-edit", { turnIndex: 1, userPosition: 0 })],
  ["regenerate", "regenerate", () => chat.regenerateLastResponse({ turnIndex: 1 })],
])("%s", (kind, call, begin) => {
  const question = kind === "edit" ? "A-edit" : "A"

  it.each([
    ["is taken by KT", () => Promise.resolve({ branch_id: 2, turn_index: 1 })],
    // The turn outlives the time the page waits for an answer; it goes on over the line.
    ["is not answered in time", () => Promise.reject(lost({ code: "ECONNABORTED" }))],
    ["a proxy gave up", () => Promise.reject(refused(502, { mayHaveRun: false }))],
    ["lost its answer", () => Promise.reject(lost({ mayHaveRun: true }))],
    [
      "was sent before the view changed",
      () => Promise.reject(lost({ superseded: true, mayHaveRun: true })),
    ],
  ])("that %s stays on the new branch until the record knows it", async (_how, answer) => {
    vi.useFakeTimers()
    vi.spyOn(console, "warn").mockImplementation(() => {})
    vi.spyOn(agentAPI, call).mockImplementation(answer)
    // The record is read before KT has written the new branch.
    const read = answerHistory(OLD, { is_processing: true })

    expect((await begin()).ok).toBe(true)
    expect(shown()[0]).toBe(question)
    expect(shown()).not.toContain("old-to-A")
    expect(branches()).toEqual([1, 2])
    expect(chat.viewingRunningBranch).toBe(true)
    await vi.advanceTimersByTimeAsync(400)
    expect(shown()).not.toContain("old-to-A")

    read.mockResolvedValue({ events: [...OLD, ...NEW[kind]] })
    await vi.advanceTimersByTimeAsync(400)
    expect(shown()).toEqual([question, "new-to-A"])
    const reads = read.mock.calls.length
    await vi.advanceTimersByTimeAsync(5000)
    expect(read).toHaveBeenCalledTimes(reads)
  })

  it.each([
    ["KT refuses", refused(409, { mayHaveRun: true }), "open"],
    ["KT fails", refused(500), "open"],
    ["never reached KT", lost({ code: "ERR_NETWORK" }), "closed"],
    ["was not sent", lost({ mayHaveRun: false }), "open"],
    ["was not sent as the view changed", lost({ superseded: true, mayHaveRun: false }), "open"],
  ])("that %s brings the old branch back", async (_how, error, wsStatus) => {
    vi.spyOn(console, "warn").mockImplementation(() => {})
    vi.spyOn(agentAPI, call).mockRejectedValue(error)
    chat.wsStatus = wsStatus
    const result = await begin()
    expect([result.ok, !!result.superseded]).toEqual([false, !!error.superseded])
    expect(!!result.error).toBe(!error.superseded)
    expect(shown()).toEqual(["A", "old-to-A"])
    expect(chat.eventsByTab.main).toEqual(OLD)
    expect(chat.branchViewByTab.main?.[1]).toBeUndefined()
    // No frame will ever say that the turn ended.
    expect(chat.processingByTab.main).toBeFalsy()
    expect(chat._streamingBranchByTab.main).toBeUndefined()
  })

  it("that KT took is not taken back because the record could not be read", async () => {
    vi.spyOn(agentAPI, call).mockResolvedValue({ branch_id: 2, turn_index: 1 })
    vi.spyOn(terrariumAPI, "getHistory").mockRejectedValue(refused(500))
    expect((await begin()).ok).toBe(true)
    expect(shown()[0]).toBe(question)
    expect(shown()).not.toContain("old-to-A")
    expect(branches()).toEqual([1, 2])
  })
})

it.each([
  ["in its own words", "Its program owns the conversation", "Its program owns the conversation"],
  [
    "in the page's words where it has them",
    { code: "jobs_running", jobs: [] },
    /^Background jobs /,
  ],
  ["as KT said it otherwise", { code: "mystery_code", message: "raw words" }, "raw words"],
])("the reason of a refusal is told %s", async (_how, detail, said) => {
  const error = refused(409)
  error.response.data = { detail }
  const post = vi.spyOn(agentAPI, "editMessage").mockRejectedValue(error)
  expect((await chat.editMessage(0, "A-edit", { turnIndex: 1 })).error).toMatch(said)
  expect(chat.branchOperationErrorByTab.main).toMatch(said)
  // KT clears the way by itself, without a question about the jobs.
  expect(post.mock.calls[0][4]).toMatchObject({ onBusy: "clear" })
})

it.each([
  ["while a turn runs, which is stopped first", { main: true }, [], "stopping"],
  // KT ends the summary by itself.
  ["while a summary is made", {}, [{ id: "c", role: "compact", status: "running" }], "starting"],
])("an edit %s", async (_when, processingByTab, more, phase) => {
  chat.processingByTab = processingByTab
  chat.messagesByTab.main.push(...more)
  answerHistory(OLD)
  let answer
  vi.spyOn(agentAPI, "editMessage").mockReturnValue(new Promise((resolve) => (answer = resolve)))
  const pending = chat.editMessage(0, "A-edit", { turnIndex: 1 })
  expect(chat.branchOperationByTab.main.phase).toBe(phase)
  answer({ turn_index: 1, branch_id: 2 })
  expect((await pending).ok).toBe(true)
  expect(chat.branchOperationByTab.main.phase).toBe("accepted")
})

describe("a creature that cannot change its history", () => {
  beforeEach(() => (chat.capabilitiesByTab = { main: { history_edit: false } }))

  it("is asked for no edit, no new answer and no way back, and the user is told", async () => {
    const posts = ["editMessage", "regenerate", "rewindTo"].map((name) =>
      vi.spyOn(agentAPI, name).mockResolvedValue({}),
    )
    const edited = await chat.editMessage(0, "no", { tabId: "main" })
    expect(edited).toMatchObject({ ok: false, error: expect.stringContaining("cannot edit") })
    const retried = await chat.regenerateLastResponse({ tabId: "main" })
    expect(retried).toMatchObject({ ok: false, error: expect.stringContaining("cannot regen") })
    await chat.rewindTo(0)
    expect(chat.branchOperationErrorByTab.main).toContain("cannot rewind")
    for (const post of posts) expect(post).not.toHaveBeenCalled()
  })

  it("a way back that is refused does not end an edit under way", async () => {
    const busy = { kind: "edit", turnIndex: 1 }
    chat.branchOperationByTab = { main: busy }
    await chat.rewindTo(0)
    expect(chat.branchOperationByTab.main).toEqual(busy)
    chat.capabilitiesByTab = { main: null }
    const error = refused(409)
    error.response.data = { detail: "another program owns it" }
    vi.spyOn(agentAPI, "rewindTo").mockRejectedValue(error)
    vi.spyOn(console, "warn").mockImplementation(() => {})
    await chat.rewindTo(0)
    expect(chat.branchOperationErrorByTab.main).toBe("another program owns it")
    expect(chat.branchOperationByTab.main).toEqual(busy)
  })
})

it.each([
  ["with event ids", (events) => events],
  ["without event ids", (events) => events.map(({ event_id: _id, ...event }) => event)],
])(
  "an edit in a record without branches waits until that record is longer, %s",
  async (_how, as) => {
    vi.spyOn(console, "warn").mockImplementation(() => {})
    const plain = (events) => as(events).map(({ turn_index: _t, branch_id: _b, ...event }) => event)
    show(plain(OLD))
    vi.spyOn(agentAPI, "editMessage").mockRejectedValue(lost({ code: "ECONNABORTED" }))
    const read = answerHistory(plain(OLD))
    expect((await chat.editMessage(0, "A-edit", {})).ok).toBe(true)
    await chat._resyncHistory("main")
    expect(shown()).toContain("A-edit")
    expect(shown()).not.toContain("old-to-A")
    read.mockResolvedValue({ events: plain([...OLD, ...NEW.edit]) })
    await chat._resyncHistory("main")
    expect(shown()).toContain("new-to-A")
  },
)

it("an edit of what is no message of the user changes nothing", async () => {
  expect((await chat.editMessage(1, "edited")).ok).toBe(false)
  expect(shown()).toEqual(["A", "old-to-A"])
})

it.each([
  ["and the record shows the old one", () => Promise.resolve({ events: OLD })],
  ["and the record cannot be read", () => Promise.reject(new Error("net"))],
])("a branch that never came is given up in the end, %s", async (_how, answer) => {
  vi.useFakeTimers()
  const ghost = { ...turn(-1, "ghost", undefined, { branch_id: 99 })[0], _optimistic: true }
  chat.eventsByTab.main.push(ghost)
  chat.branchViewByTab = { main: { 1: 99 } }
  chat._streamingBranchByTab.main = { turnIndex: 1, branchId: 99 }
  chat.processingByTab.main = true
  chat._rebuildMessages("main")
  expect(shown()).toEqual(["ghost"])
  vi.spyOn(terrariumAPI, "getHistory").mockImplementation(answer)
  const pending = { active: true, expectedBranchByTurn: { 1: 99 }, retries: 40 }
  chat._branchResyncPendingByTab.main = pending
  chat._scheduleBranchResync("main")
  await vi.advanceTimersByTimeAsync(400)
  expect(shown()).toEqual(["A", "old-to-A"])
  expect(chat.processingByTab.main).toBe(false)
  expect(chat._branchResyncTimers.main).toBeUndefined()
})

it("the record is read again at the end of the turn, and once more when that failed", async () => {
  vi.useFakeTimers()
  const read = answerHistory([...OLD, ...NEW.edit])
  read.mockRejectedValueOnce(new Error("net"))
  chat._markBranchResyncPending("main")
  chat._onMessage({ type: "processing_end", source: "main" })
  await vi.advanceTimersByTimeAsync(400)
  expect(shown()).toEqual(["A", "old-to-A"])
  await vi.advanceTimersByTimeAsync(400)
  expect(shown()).toEqual(["A-edit", "new-to-A"])
})

describe("the branch that is viewed", () => {
  const second = turn(9, "B", "to-B", { turn_index: 2, path: [[1, 1]] })

  it("stays the one the user chose when the record is read again", async () => {
    chat.branchViewByTab.main = { 1: 1 }
    answerHistory([...OLD, ...NEW.edit])
    await chat._resyncHistory("main")
    expect(shown()).toEqual(["A", "old-to-A"])
  })

  it("may be an older one below which a new branch begins", async () => {
    chat.branchViewByTab.main = { 1: 1 }
    const pending = { active: true, expectedBranchByTurn: { 2: 1 } }
    chat._branchResyncPendingByTab.main = pending
    answerHistory([...OLD, ...NEW.edit, ...second])
    expect(await chat._resyncHistory("main")).toBe(true)
    expect(shown()).toEqual(["A", "old-to-A", "B", "to-B"])
    expect(chat._branchResyncPendingByTab.main).toBeUndefined()
  })

  it("is not taken for the awaited one while that is only there below another", async () => {
    chat.branchViewByTab.main = { 1: 2 }
    const pending = { active: true, retries: 0, expectedBranchByTurn: { 1: 2, 2: 1 } }
    chat._branchResyncPendingByTab.main = pending
    chat.messagesByTab.main = [{ id: "local", role: "assistant", content: "local" }]
    answerHistory([...OLD, ...second])
    await chat._resyncHistory("main")
    expect(shown()).toEqual(["local"])
    expect(chat._branchResyncPendingByTab.main.active).toBe(true)
  })

  it("gets nothing of a turn that runs on another one, only the count of its jobs", () => {
    const at = { source: "main", turn_index: 1, branch_id: 2 }
    const frame = (type, more) => chat._onMessage({ type, ...at, ...more })
    const job = { name: "bash", job_id: "job_1" }
    chat.branchViewByTab = { main: { 1: 1 } }
    chat._streamingBranchByTab = { main: { turnIndex: 1, branchId: 2 } }
    frame("text", { content: "elsewhere" })
    frame("activity", { activity_type: "tool_start", args: {}, ...job })
    expect(chat.processingByTab.main).toBe(true)
    expect(chat.viewingRunningBranch).toBe(false)
    expect(chat.runningJobCountForTab("main")).toBe(1)
    expect(chat.runningJobs.job_1.promotable).toBe(true)
    frame("activity", { activity_type: "task_promoted", job_id: "job_1" })
    expect(chat.runningJobs.job_1.promotable).toBe(false)
    frame("activity", { activity_type: "tool_done", ...job })
    expect(chat.runningJobCountForTab("main")).toBe(0)
    expect(shown()).toEqual(["A", "old-to-A"])
  })
})

it.each([{ turnIndex: 1 }, {}])(
  "a new answer keeps what joined the turn on the screen, named by %o",
  async (named) => {
    const at = { turn_index: 1, branch_id: 1 }
    const wire = { activity: "wire_inbound", from: "ann", content: "a note" }
    const [question, start, answer, end] = OLD
    const rows = [
      ...[question, { type: "user_message", content: "A", ...at }, start],
      { type: "user_input_injected", content: "and this", ...at },
      { type: "inbound_message", content: "a note", notice: wire, ...at },
      ...[answer, end],
    ]
    show(rows.map((row, i) => ({ ...row, event_id: i + 1 })))
    const drawn = () =>
      chat.messagesByTab.main
        .filter((row) => row.role !== "assistant")
        .map((row) => row.from ?? row.content)
    const joined = ["A", "and this", "ann"]
    expect(drawn()).toEqual(joined)
    answerHistory(chat.eventsByTab.main)
    let sent
    vi.spyOn(agentAPI, "regenerate").mockImplementation(async (_sid, _cid, options) => {
      sent = { options, drawn: drawn(), all: shown() }
      return { status: "ok", turn_index: 1, branch_id: 2 }
    })
    await chat.regenerateLastResponse({ ...named, tabId: "main" })
    expect(sent.options.locator).toEqual({ eventId: 2, turnIndex: 1, branchId: 1 })
    expect(sent.options.onBusy).toBe("clear")
    expect(sent.drawn).toEqual(joined)
    expect(sent.all).not.toContain("old-to-A")
  },
)
