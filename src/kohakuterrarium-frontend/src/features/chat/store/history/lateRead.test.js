import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { useChatStore } from "../chat"
import { isOpenQuestion } from "@/state/message/widgetModel"
import { terrariumAPI } from "@/platform/api/api"

const TURN = { turn_index: 1, branch_id: 1 }
const ASKED = "q_1a2b3c-1"
const ruby = { by: "Ruby", text: "Fine by me" }
const question = {
  renderer: "kt.confirm",
  version: 1,
  title: "",
  spec: { question_id: "q_1a2b3c", number: 1, prompt: "Merge?" },
  state: {},
}
const widget = { renderer: "x.y", version: 1, title: "", spec: {}, state: { page: 1 } }

const row = (type, extra) => ({ type, ...TURN, ...extra })
const shown = (extra) => ({ surface: "chat", interactive: true, ...extra })
const LOG = [
  row("user_message", { content: "hi" }),
  row("processing_start"),
  row("text_chunk", { content: "one", chunk_seq: 0 }),
  row("inline_ui_state", { ui_turn: 1, ui_branch: 1, block: "b", state: { on: false } }),
  row("tool_call", { name: "read", call_id: "a", args: {} }),
  row("widget", shown({ widget_id: "w1", ...widget })),
  row("widget", shown({ widget_id: ASKED, ...question, asks: true })),
]

/** A page of the history with the rows `log`, read when the log had come to `position`. */
function page(log, position, extra = {}) {
  const events = log.map((one, at) => ({ ...one, event_id: at + 1, _history_key: `e:${at + 1}` }))
  return {
    events,
    messages: [],
    history_page: {
      version: 1,
      stream: "events",
      history_id: "h1",
      before: null,
      after: `a${events.length}`,
      has_older: false,
      has_newer: false,
      reset_required: false,
    },
    live_job_ids: ["a"],
    is_processing: false,
    live: { position, text: "", ...TURN },
    ...extra,
  }
}

const frame = (type, extra = {}) => ({ type, source: "root", ...TURN, ...extra })
const activity = (activity_type, extra) => frame("activity", { activity_type, ...extra })
const FRAMES = {
  "a question that ends": [frame("widget_close", { event_id: ASKED, payload: { input_id: "i" } })],
  "what a manager says to a question": [
    frame("widget_state", { event_id: ASKED, state: { said: [ruby], done: [0] } }),
  ],
  "a question that is replaced": [frame("ui_supersede", { event_id: ASKED })],
  "a widget's state": [frame("widget_state", { event_id: "w1", state: { page: 2 } })],
  "a widget's change": [frame("widget", { update_target: "w1", payload: { title: "New" } })],
  "a new widget": [frame("widget", shown({ event_id: "w2", payload: widget }))],
  "the state of a block in a reply": [
    frame("inline_ui_state", { ui_turn: 1, ui_branch: 1, block: "b", state: { on: true } }),
  ],
  "a message of another page": [
    frame("user_input", { content: "from the phone", pending_id: "c_z", turn_index: 2 }),
  ],
  "a moved folder": [frame("workspace_moved", { event_id: 99, notice: "moved" })],
  text: [frame("text", { content: "more" })],
  "a picture": [frame("image", { url: "/i.png" })],
  reasoning: [
    activity("assistant_reasoning", {
      _kt_assistant_segments: [{ type: "reasoning", text: "hm" }],
    }),
  ],
  "a finished call": [activity("tool_done", { name: "read", job_id: "a", result: "ok" })],
  "a failed call": [activity("tool_error", { name: "read", job_id: "a", result: "no" })],
  "a call that goes to the background": [activity("task_promoted", { name: "read", job_id: "a" })],
  "a background result": [activity("background_result", { name: "bash", job_id: "z" })],
  "a stop": [activity("interrupt", { stopped_by: "user" })],
  "an error": [activity("processing_error", { error: "bad", error_type: "E" })],
  "a cleared conversation": [activity("context_cleared", { messages_cleared: 3 })],
  "a compaction": [
    activity("compact_start", { compact_round: 1 }),
    activity("compact_complete", { compact_round: 1, summary: "s" }),
  ],
  "a message of another creature": [activity("wire_inbound", { from: "x", content_preview: "p" })],
  "a trigger": [activity("trigger_fired", { detail: "t" })],
  "a pearl": [frame("pearl_version", { version_id: "p1", pearl_id: "p", title: "t" })],
}

let chat
let read
beforeEach(() => {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval"] })
})
afterEach(() => {
  chat._cleanup()
  vi.useRealTimers()
  vi.restoreAllMocks()
})

/** A chat that shows `LOG`, which had come to position 10. */
async function open() {
  chat?._cleanup()
  setActivePinia(createPinia())
  chat = useChatStore("s1")
  Object.assign(chat, {
    _instanceId: "i",
    _instanceGraphId: "g",
    activeTab: "root",
    tabs: ["root"],
  })
  read = vi.spyOn(terrariumAPI, "getHistoryPage").mockReset()
  read.mockResolvedValueOnce(page(LOG, 10))
  await chat._loadHistory("root")
}

/** Ask for the history again, and do `meanwhile` before its answer `late` comes. */
async function readWhile(meanwhile, late = page(LOG, 10)) {
  let give
  read.mockImplementationOnce(() => new Promise((resolve) => (give = resolve)))
  const reading = chat._resyncHistory("root")
  await vi.waitFor(() => expect(give).toBeTypeOf("function"))
  meanwhile()
  give(late)
  return reading
}

/** Show `frames`, the first of them at `position` in the log. */
function tell(frames, position) {
  frames.forEach((one, at) => chat._onMessage({ ...one, log_position: position + at }))
}

const NOT_SHOWN = ["id", "timestamp", "startedAt", "began", "waitChangedAt", "_historyDetails"]
/** What the page shows, but for ids and times it makes up by itself. */
const screen = () =>
  JSON.parse(
    JSON.stringify(
      {
        rows: chat.messagesByTab.root,
        blocks: chat.inlineUiStateByTab.root,
        jobs: chat.runningJobs,
      },
      (key, value) => (NOT_SHOWN.includes(key) ? undefined : value),
    ),
  )
const asked = () => chat.messagesByTab.root.find((one) => one.eventId === ASKED)

describe("a history that comes later than what happened since", () => {
  it.each(Object.entries(FRAMES))("does not undo %s", async (_, frames) => {
    await open()
    await readWhile(() => {})
    const before = screen()
    tell(frames, 20)
    const after = screen()
    expect(after).not.toEqual(before)

    await open()
    await readWhile(() => tell(frames, 20))
    expect(screen()).toEqual(after)
  })

  it("does not undo what was done here and has not arrived yet", async () => {
    await open()
    chat._ws = { readyState: WebSocket.OPEN, send() {}, close() {} }
    const own = () => chat.messagesByTab.root.filter((one) => one.content === "mine")
    await readWhile(() => {
      chat.submitUIReply("root", ASKED, "yes", {})
      chat.send("mine")
    })
    expect(isOpenQuestion(asked())).toBe(false)
    expect(own()).toHaveLength(1)
    // Asked for after it was done here, answered before the server had it.
    await readWhile(() => {})
    expect(isOpenQuestion(asked())).toBe(false)
    expect(own()).toHaveLength(1)
  })

  it("does not lose a message of a channel", async () => {
    await open()
    const said = (message_id, content) => ({ message_id, content, sender: "x", channel: "c" })
    chat.messagesByTab["ch:c"] = []
    const stream = { stream: "channel" }
    const channel = () => {
      const { history_page, ...rest } = page([], 0)
      const messages = [{ ...said("m1", "first"), _history_key: "c:1" }]
      return { ...rest, messages, history_page: { ...history_page, ...stream }, live: undefined }
    }
    read.mockResolvedValueOnce(channel())
    await chat._loadHistory("ch:c")
    let give
    read.mockImplementationOnce(() => new Promise((resolve) => (give = resolve)))
    const reading = chat._resyncHistory("ch:c")
    await vi.waitFor(() => expect(give).toBeTypeOf("function"))
    chat._onMessage({ type: "channel_message", source: "channel", ...said("m2", "second") })
    give(channel())
    await reading
    expect(chat.messagesByTab["ch:c"].map((one) => one.content)).toEqual(["first", "second"])
  })

  it.each([
    ["a machine that is silent", { is_processing: null }],
    ["a process that is held up", { is_processing: true, from_file: true }],
  ])("keeps the reply being written, which the copy of %s does not know", async (_, copy) => {
    await open()
    tell(FRAMES.text, 20)
    const before = screen()
    expect(JSON.stringify(before)).toContain("more")
    for (let times = 0; times < 2; times++) {
      expect(await readWhile(() => {}, page(LOG, 0, { live: undefined, ...copy }))).toBe(true)
      expect(screen()).toEqual(before)
    }
    // What is written next goes on from there, and the creature's own word replaces it.
    tell([frame("text", { content: " and on" })], 21)
    expect(JSON.stringify(screen())).toContain("more and on")
    const all = [...LOG, row("text_chunk", { content: "more and on.", chunk_seq: 1 })]
    await readWhile(() => {}, page(all, 30))
    expect(JSON.stringify(screen()).match(/more and on/g)).toHaveLength(1)
  })

  it("leaves a question as the last word on it says, whichever answer comes last", async () => {
    const close = frame("widget_close", { event_id: ASKED, payload: { input_id: "i" } })
    const again = frame("widget", shown({ event_id: ASKED, payload: question }))
    const ended = page([...LOG, row("widget_close", { widget_id: ASKED, input_id: "i" })], 20)
    await open()
    // Answered; the answer was taken back while a history was read that knows only the first.
    await readWhile(() => tell([close, again], 20), ended)
    expect(isOpenQuestion(asked())).toBe(true)
    // Answered again, while one is read in which it is open.
    await readWhile(() => tell([close], 22), page(LOG, 21))
    expect(isOpenQuestion(asked())).toBe(false)
  })
})

it("takes a history that reaches to what happened since, at once and without showing it twice", async () => {
  await open()
  const stop = row("activity:interrupt", { stopped_by: "user" })
  const closed = row("widget_close", { widget_id: ASKED, input_id: "i" })
  const frames = [...FRAMES["a question that ends"], ...FRAMES["a stop"]]
  const reading = readWhile(() => tell(frames, 20), page([...LOG, closed, stop], 21))
  expect(await reading).toBe(true)
  expect(isOpenQuestion(asked())).toBe(false)
  expect(chat.messagesByTab.root.filter((one) => one.role === "stopped")).toHaveLength(1)
})

it("asks again for a history that was out of date before it came, a few times at most", async () => {
  await open()
  const state = (value) => frame("widget_state", { event_id: "w1", state: { page: value } })
  expect(await readWhile(() => tell([state(2)], 20))).toBe(false)
  const done = row("widget_state", { widget_id: "w1", state: { page: 2 } })
  read.mockResolvedValueOnce(page([...LOG, done, row("text_chunk", { content: " two" })], 21))
  const before = read.mock.calls.length
  await vi.advanceTimersByTimeAsync(1000)
  expect(read.mock.calls.length).toBe(before + 1)
  expect(JSON.stringify(screen())).toContain('"content":" two"')

  // Something else happens during every read.
  let place = 30
  read.mockImplementation(async () => {
    tell([state(place)], (place += 1))
    return page(LOG, 21)
  })
  const settled = read.mock.calls.length
  await chat._resyncHistory("root")
  await vi.advanceTimersByTimeAsync(60_000)
  const reads = read.mock.calls.length - settled
  expect(reads).toBeGreaterThan(1)
  expect(reads).toBeLessThan(6)
})
