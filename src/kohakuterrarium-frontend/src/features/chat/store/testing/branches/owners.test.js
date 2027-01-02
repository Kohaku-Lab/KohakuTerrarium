/**
 * An edit or a new answer whose place in the chat somebody else has taken meanwhile: what
 * still comes of it changes nothing there.
 */

import { beforeEach, describe, expect, it, vi } from "vitest"

import { _replayEvents } from "@/features/chat/store/chat"
import { agentAPI, terrariumAPI } from "@/platform/api/api"
import { openChat, turn, useFreshChat, words } from "../openChat"

useFreshChat()

const OLD = turn(1, "A", "old-to-A")
const NEW = turn(5, "A-edit", "new-to-A", { branch_id: 2 })
const refused = Object.assign(new Error("refused"), { response: { status: 409 } })
const lost = Object.assign(new Error("no answer"), { mayHaveRun: true })
const DONE = { status: "completed", turn_index: 1, branch_id: 2 }

/** The calls of `api[name]`, each waiting until the test settles it. */
function hold(api, name) {
  const calls = []
  vi.spyOn(api, name).mockImplementation(
    () => new Promise((resolve, reject) => calls.push({ resolve, reject })),
  )
  return async (number = 0) => {
    await vi.waitFor(() => expect(calls.length).toBeGreaterThan(number))
    return calls[number]
  }
}

let chat
beforeEach(() => {
  vi.useFakeTimers()
  vi.spyOn(console, "warn").mockImplementation(() => {})
  chat = openChat({ eventsByTab: { main: [...OLD] } })
  chat.messagesByTab.main = _replayEvents([], OLD).messages
})
const edit = (text = "A-edit", tabId = "main") =>
  chat.editMessage(0, text, { turnIndex: 1, userPosition: 0, latestBranch: 1, tabId })
const again = () => chat.regenerateLastResponse({ turnIndex: 1, tabId: "main" })

/** Everything of the chat that a late answer could change. */
const whole = () =>
  JSON.parse(
    JSON.stringify([
      ...[chat.messagesByTab, chat.eventsByTab, chat.branchViewByTab, chat.processingByTab],
      ...[chat.branchOperationByTab, chat.branchOperationErrorByTab],
      chat._branchResyncPendingByTab,
    ]),
  )

const TAKEN = {
  "another session": () => {
    chat.resetForRouteSwitch()
    openChat({ _instanceId: "g2", _instanceGraphId: "g2" })
  },
  "the tab, opened again": () => {
    chat.closeTab("main")
    openChat()
  },
}
/** How far it was when that happened, and how it ends after that. */
const STAGES = {
  "refused after that": async (post) => {
    const sent = await post()
    return () => sent.reject(refused)
  },
  "without an answer after that": async (post) => {
    const sent = await post()
    return () => sent.reject(lost)
  },
  "done, and its record comes after that": async (post, read) => {
    ;(await post()).resolve(DONE)
    const reading = await read()
    return () => reading.resolve({ events: [...OLD, ...NEW], is_processing: false })
  },
  "done, and its record fails after that": async (post, read) => {
    ;(await post()).resolve(DONE)
    const reading = await read()
    return () => reading.reject(new Error("read failed"))
  },
}

describe.each([
  ["editMessage", () => edit()],
  ["regenerate", () => again()],
])("%s", (call, begin) => {
  const rows = Object.keys(TAKEN).flatMap((by) => Object.keys(STAGES).map((how) => [by, how]))
  it.each(rows)("its place is taken by %s: %s", async (by, how) => {
    const [post, read] = [hold(agentAPI, call), hold(terrariumAPI, "getHistory")]
    const pending = begin()
    const ends = await STAGES[how](post, read)
    TAKEN[by]()
    chat.messagesByTab.main = [{ id: "fresh", role: "user", content: "fresh" }]
    const before = whole()
    ends()
    expect(await pending).toMatchObject({ ok: false, superseded: true })
    await vi.advanceTimersByTimeAsync(1000)
    expect(whole()).toEqual(before)
    expect(chat._branchResyncTimers).toEqual({})
  })

  it("is not sent when its session is left at once", async () => {
    const post = vi.spyOn(agentAPI, call).mockResolvedValue(DONE)
    const pending = begin()
    chat.resetForRouteSwitch()
    expect(await pending).toMatchObject({ ok: false, superseded: true })
    expect(post).not.toHaveBeenCalled()
  })

  it.each(["still works", "is done"])("a newer one that %s keeps its place", async (state) => {
    const post = hold(agentAPI, call)
    const newest = turn(9, "newest", "newest-answer", { branch_id: 3 })
    const record = { events: [...OLD, ...newest], is_processing: false }
    vi.spyOn(terrariumAPI, "getHistory").mockResolvedValue(record)
    const older = begin()
    const first = await post(0)
    // The end of the turn comes over the line before the answer to the request.
    chat._onMessage({ type: "idle", source: "main" })
    const newer = begin()
    const second = await post(1)
    if (state === "is done") {
      chat._onMessage({ type: "idle", source: "main" })
      second.resolve({ ...DONE, branch_id: 3 })
      await newer
      expect(words(chat.messagesByTab.main)).toEqual(["newest", "newest-answer"])
    }
    const before = whole()
    first.reject(refused)
    expect(await older).toMatchObject({ ok: false, superseded: true })
    expect(whole()).toEqual(before)
  })
})

it("a late read for an edit without an answer does not reach the tab that was opened again", async () => {
  vi.spyOn(agentAPI, "editMessage").mockRejectedValue(lost)
  const read = hold(terrariumAPI, "getHistory")
  await edit()
  await vi.advanceTimersByTimeAsync(400)
  const reading = await read()
  TAKEN["the tab, opened again"]()
  chat._branchResyncPendingByTab.main = { active: true, expectedBranchByTurn: { 1: 7 } }
  const before = whole()
  reading.resolve({ events: [...OLD, ...NEW] })
  await vi.advanceTimersByTimeAsync(1000)
  expect(whole()).toEqual(before)
})

it.each([
  ["with its answer", (sent) => sent.resolve(DONE)],
  ["without an answer", (sent) => sent.reject(lost)],
])("one that ended while the line was down is over, %s", async (_how, ends) => {
  const record = { events: [...OLD, ...NEW], is_processing: false }
  vi.spyOn(terrariumAPI, "getHistory").mockResolvedValue(record)
  const post = hold(agentAPI, "regenerate")
  const pending = again()
  ends(await post())
  await pending
  await vi.advanceTimersByTimeAsync(1000)
  // Another version can be looked at again, and answered again.
  expect(chat.selectBranch(1, 1, "main")).toBe(true)
  expect(words(chat.messagesByTab.main)).toEqual(["A", "old-to-A"])
})

it("the tries that an older edit used up are not missing to a newer one", async () => {
  vi.spyOn(terrariumAPI, "getHistory").mockResolvedValue({ events: OLD, is_processing: true })
  const post = hold(agentAPI, "editMessage")
  const older = edit("older")
  ;(await post(0)).reject(lost)
  await older
  chat._branchResyncPendingByTab.main.retries = 40
  chat._onMessage({ type: "idle", source: "main" })
  void edit("newer")
  await post(1)
  const before = whole()
  await vi.advanceTimersByTimeAsync(350)
  expect(whole()).toEqual(before)
  expect(chat.processingByTab.main).toBe(true)
})

describe("on a tab that is not the active one", () => {
  const draft = { id: "other", role: "user", content: "other draft" }
  beforeEach(() => {
    Object.assign(chat, { tabs: ["main", "other"], activeTab: "other" })
    chat.messagesByTab.other = [draft]
  })

  it.each([
    ["is done, though the turn ended before the answer", true],
    ["is refused", false],
  ])("an edit that %s stays there", async (_how, taken) => {
    const record = { events: [...OLD, ...NEW], is_processing: false }
    const read = vi.spyOn(terrariumAPI, "getHistory").mockResolvedValue(record)
    const post = hold(agentAPI, "editMessage")
    const pending = edit()
    const sent = await post()
    expect(words(chat.messagesByTab.main)).toContain("A-edit")
    if (taken) {
      chat._onMessage({ type: "idle", source: "main" })
      sent.resolve(DONE)
    } else sent.reject(refused)
    expect((await pending).ok).toBe(taken)
    const shown = taken ? ["A-edit", "new-to-A"] : ["A", "old-to-A"]
    expect(words(chat.messagesByTab.main)).toEqual(shown)
    if (taken) expect(read).toHaveBeenCalledWith("g1", "main")
    expect(chat.branchOperationErrorByTab).toEqual({ main: taken ? null : "refused" })
    expect(chat.messagesByTab.other).toEqual([draft])
    expect(chat.activeTab).toBe("other")
  })
})
