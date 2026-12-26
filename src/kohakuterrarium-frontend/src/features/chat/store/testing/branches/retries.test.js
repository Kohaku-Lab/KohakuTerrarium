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
const refused = (status) => Object.assign(new Error("refused"), { response: { status } })
const lost = (code) => Object.assign(new Error("no answer"), { code })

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
    ["is not answered in time", () => Promise.reject(lost("ECONNABORTED"))],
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
    ["KT refuses", refused(400), "open"],
    ["KT fails", refused(500), "open"],
    ["never reached KT", lost("ERR_NETWORK"), "closed"],
  ])("that %s brings the old branch back", async (_how, error, wsStatus) => {
    vi.spyOn(console, "warn").mockImplementation(() => {})
    vi.spyOn(agentAPI, call).mockRejectedValue(error)
    chat.wsStatus = wsStatus
    expect((await begin()).ok).toBe(false)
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
  ["with event ids", (events) => events],
  ["without event ids", (events) => events.map(({ event_id: _id, ...event }) => event)],
])(
  "an edit in a record without branches waits until that record is longer, %s",
  async (_how, as) => {
    vi.spyOn(console, "warn").mockImplementation(() => {})
    const plain = (events) => as(events).map(({ turn_index: _t, branch_id: _b, ...event }) => event)
    show(plain(OLD))
    vi.spyOn(agentAPI, "editMessage").mockRejectedValue(lost("ECONNABORTED"))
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
