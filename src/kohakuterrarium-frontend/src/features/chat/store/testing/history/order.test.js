/** Reads of the record while the chat goes on: only what is newer than the screen is shown. */

import { beforeEach, describe, expect, it, vi } from "vitest"

import { terrariumAPI } from "@/platform/api/api"
import { clearAttentionRegistry, workForScope } from "@/state/attention/attention"
import { answerHistory, holdHistory, openChat, turn, useFreshChat, words } from "../openChat"

useFreshChat()

let chat
beforeEach(() => (chat = openChat()))
const shown = () => words(chat.messagesByTab.main)
const act = (activity_type, fields) => chat._handleActivity("main", { activity_type, ...fields })
const next = turn(5, "q2", "a2", { turn_index: 2, path: [[1, 1]] })

describe("a read that ends too late", () => {
  it("does not take away what was said meanwhile", async () => {
    const read = holdHistory()
    const load = chat._loadHistory("main")
    const answer = await read()
    chat._addMsg("main", { id: "live", role: "assistant", content: "live" })
    answer(turn(1, "stale"))
    expect(await load).toBe(false)
    expect(shown()).toEqual(["live"])
  })

  it.each([1, 2])("does not undo a call that ended meanwhile on branch %i", async (branch_id) => {
    chat.branchViewByTab = { main: { 1: 1 } }
    const read = holdHistory()
    const load = chat._loadHistory("main")
    const answer = await read()
    const job = { name: "bash", job_id: "job_1", turn_index: 1, branch_id }
    act("tool_start", { ...job, args: {} })
    act("tool_done", { ...job, output: "ok" })
    answer([
      { type: "processing_start", event_id: 1 },
      { type: "tool_call", name: "bash", call_id: "job_1", event_id: 2, args: {} },
    ])
    expect(await load).toBe(false)
    if (branch_id === 2) expect(chat.messagesByTab.main).toEqual([])
    else expect(chat.messagesByTab.main[0].parts).toMatchObject([{ status: "done", result: "ok" }])
    expect(chat.runningJobs.job_1).toBeUndefined()
  })

  it("does not take the place of one that was asked for after it", async () => {
    const read = holdHistory()
    const older = chat._resyncHistory("main")
    const newer = chat._resyncHistory("main")
    const [first, second] = [await read(0), await read(1)]
    second([...turn(1, "q1", "a1"), ...next])
    expect(await newer).toBe(true)
    first(turn(1, "q1", "old"))
    expect(await older).toBe(false)
    expect(shown()).toEqual(["q1", "a1", "q2", "a2"])
  })
})

it("a record that ends before what is shown changes nothing", async () => {
  const read = answerHistory([...turn(1, "q1", "a1"), ...next])
  await chat._resyncHistory("main")
  read.mockResolvedValue({ events: turn(1, "q1", "old") })
  expect(await chat._resyncHistory("main")).toBe(true)
  expect(shown()).toEqual(["q1", "a1", "q2", "a2"])
})

it("a read that fails leaves the chat as it is", async () => {
  chat.messagesByTab.main = [{ id: "kept", role: "assistant", content: "kept" }]
  vi.spyOn(terrariumAPI, "getHistory").mockRejectedValue(new Error("offline"))
  expect(await chat._loadHistory("main")).toBe(false)
  expect(shown()).toEqual(["kept"])
})

it("the record says whether a turn runs, unless one began since it was asked for", async () => {
  clearAttentionRegistry()
  const events = turn(1, "A")
  const work = () => workForScope("default")
  answerHistory(events, { is_processing: true })
  await chat._resyncHistory("main")
  expect(chat.processingByTab.main).toBe(true)
  // Known from the record, so it does not count as one that has just begun.
  expect(work()).toMatchObject({ busy: true, status: "running", started: 0 })
  terrariumAPI.getHistory.mockResolvedValue({ events, is_processing: false })
  await chat._resyncHistory("main")
  expect(work()).toMatchObject({ busy: false, started: 0 })

  const read = holdHistory()
  const stale = chat._resyncHistory("main")
  const answer = await read()
  chat._onMessage({ type: "processing_start", source: "main" })
  answer(events, { is_processing: false })
  await stale
  expect(work()).toMatchObject({ busy: true, started: 1 })
  clearAttentionRegistry()
})

describe("the jobs that run", () => {
  const minute = 60_000
  const job = (startedAt) => ({
    name: "x",
    type: "subagent",
    startedAt,
    tab: "main",
    promotable: true,
  })
  const START = { type: "processing_start", event_id: 1 }
  const CALL = { type: "subagent_call", name: "x", job_id: "j", event_id: 2, task: "scan" }
  const END = { type: "subagent_result", name: "x", job_id: "j", event_id: 3, output: "done" }
  const GONE = { ...END, output: "", error: "KT started again", interrupted: true }

  // `known`: when the page heard of its start, in ms from now.
  it.each([
    ["ends in the record", -minute, [START, CALL, END], false],
    ["was closed when KT started again", -minute, [START, CALL, GONE], false],
    ["runs in the record", -minute, [START, CALL], true],
    ["runs in the record and was not known", null, [START, CALL], true],
    ["began after the record was asked for", minute, [START], true],
  ])("one that %s", async (_how, known, events, runs) => {
    const startedAt = known === null ? null : Date.now() + known
    if (startedAt) chat.runningJobs = { j: job(startedAt) }
    const read = answerHistory(events, { is_processing: runs })
    for (const load of ["_resyncHistory", "_loadHistory"]) {
      await chat[load]("main")
      expect("j" in chat.runningJobs, load).toBe(runs)
    }
    expect(read).toHaveBeenCalledTimes(2)
    if (runs) expect(chat.runningJobs.j).toMatchObject({ type: "subagent", tab: "main" })
    // What only the page knows of it stays.
    if (runs && startedAt) expect(chat.runningJobs.j).toMatchObject({ startedAt, promotable: true })
  })

  it("are not forgotten by a change of the branch, which reads nothing", () => {
    chat.runningJobs = { other: job(Date.now() - minute) }
    chat.eventsByTab = { main: [START, CALL] }
    chat._rebuildMessages("main")
    expect(Object.keys(chat.runningJobs).toSorted()).toEqual(["j", "other"])
  })
})
