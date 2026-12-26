import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, expect, it, vi } from "vitest"
import { defineComponent } from "vue"

import { useWorkContext } from "./workContext"
import {
  attentionForScope,
  clearAttentionRegistry,
  subscribeAttention,
  subscribeAttentionEdges,
} from "@/state/attention/attention"
import { useChatStore } from "@/features/chat/store/chat"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useTabsStore } from "@/state/tabs/tabs"
import { terrariumAPI } from "@/platform/api/api"

it("never relabels an old binding as work from the newly selected host", async () => {
  vi.useFakeTimers()
  const history = vi
    .spyOn(terrariumAPI, "getHistory")
    .mockResolvedValue({ events: [], is_processing: true })
  const pages = vi.spyOn(terrariumAPI, "getHistoryPage")
  const values = new Map()
  vi.stubGlobal("localStorage", {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, String(value)),
  })
  const sockets = []
  class Socket {
    static OPEN = 1
    static CLOSED = 3
    constructor(url) {
      this.url = url
      this.readyState = 0
      sockets.push(this)
    }
    close() {
      this.readyState = Socket.CLOSED
    }
  }
  vi.stubGlobal("WebSocket", Socket)
  setActivePinia(createPinia())
  clearAttentionRegistry()
  const hosts = useHostsStore()
  const remote = hosts.addHost({ name: "Remote", url: "https://remote.test" })
  const other = hosts.addHost({ name: "Other", url: "https://other.test" })
  const tabs = useTabsStore()
  tabs.byId = { live: { kind: "attach", target: "same-session" } }
  tabs.activeId = "live"
  wrapper = mount(
    defineComponent({ setup: () => ({ work: useWorkContext() }), render: () => null }),
  )
  chat = useChatStore("same-session")
  const instance = {
    id: "same-session",
    graph_id: "same-session",
    type: "creature",
    creatures: [{ name: "alice" }],
    channels: [],
  }
  const send = (socket, frame) =>
    socket.onmessage({ data: JSON.stringify({ source: "alice", ...frame }) })
  chat.initForInstance(instance)
  chat._historyLoaded = true
  send(sockets[0], { type: "processing_start" })
  expect(wrapper.vm.work).toMatchObject({ hostId: null, status: "running", started: 1 })
  hosts.setActive(remote)
  expect(wrapper.vm.work).toBeNull()
  send(sockets[0], { type: "confirm", interactive: true, event_id: "old-prompt" })
  expect(wrapper.vm.work).toBeNull()
  hosts.setActive(null)
  expect(wrapper.vm.work).toMatchObject({ hostId: null, status: "waiting" })
  const oldMessage = sockets[0].onmessage
  hosts.setActive(remote)
  chat.initForInstance(instance)
  expect(sockets).toHaveLength(2)
  expect(sockets[0].readyState).toBe(Socket.CLOSED)
  expect(wrapper.vm.work).toMatchObject({ hostId: remote, status: "idle", started: 0 })
  oldMessage({ data: JSON.stringify({ type: "processing_error", source: "alice" }) })
  expect(wrapper.vm.work.status).toBe("idle")
  chat._publishWorkSnapshot("alice", true)
  expect(wrapper.vm.work).toMatchObject({ hostId: remote, status: "running", started: 0 })
  chat._historyLoaded = true
  hosts.setActive(other)
  send(sockets[1], { type: "processing_end" })
  expect(wrapper.vm.work).toBeNull()
  sockets[1].onclose()
  await vi.advanceTimersByTimeAsync(1000)
  expect(history).not.toHaveBeenCalled()
  expect(sockets).toHaveLength(2)
  hosts.setActive(remote)
  expect(wrapper.vm.work).toMatchObject({ hostId: remote, status: "ready", started: 0 })
  chat.initForInstance(instance)
  expect(sockets).toHaveLength(3)
  expect(sockets[2].url).toContain("remote.test")
  const original = [...chat.messagesByTab.alice]
  let resolveHistory
  history.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        resolveHistory = resolve
      }),
  )
  const full = chat._resyncHistory("alice", { full: true })
  await vi.advanceTimersByTimeAsync(0)
  hosts.setActive(other)
  resolveHistory({
    events: [{ type: "user_message", content: "not applied", event_id: 1 }],
    is_processing: true,
  })
  expect(await full).toBe(false)
  expect(chat.messagesByTab.alice).toEqual(original)
  hosts.setActive(remote)
  let resolvePage
  pages.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        resolvePage = resolve
      }),
  )
  const paged = chat.initHistoryPage("alice")
  hosts.setActive(other)
  resolvePage({
    events: [{ type: "user_message", content: "not applied", event_id: 1 }],
    is_processing: true,
    live_job_ids: ["wrong-host-job"],
    history_page: { history_id: "host-head", stream: "events", has_older: false, has_newer: false },
  })
  expect((await paged).applied).not.toBe(true)
  expect(chat.messagesByTab.alice).toEqual(original)
  expect(chat.runningJobCountForTab("alice")).toBe(0)
  const count = pages.mock.calls.length
  expect((await chat.initHistoryPage("alice")).applied).not.toBe(true)
  expect(pages).toHaveBeenCalledTimes(count)
  hosts.setActive(remote)
  hosts.setUserSession(remote, { userToken: "new-user-token", user: { id: 7 } })
  expect(wrapper.vm.work).toBeNull()
  const oldSocket = sockets.at(-1)
  send(oldSocket, { type: "processing_start" })
  expect(wrapper.vm.work).toBeNull()
  const ticket = { status: 200, ok: true, json: async () => ({ ticket: "t" }) }
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ticket),
  )
  chat.initForInstance(instance)
  await vi.advanceTimersByTimeAsync(0)
  expect(sockets.at(-1)).not.toBe(oldSocket)
  expect(oldSocket.readyState).toBe(Socket.CLOSED)
  expect(wrapper.vm.work).toMatchObject({ status: "idle", started: 0 })
})

let wrapper, chat, unsubscribeEdges
afterEach(() => {
  wrapper?.unmount()
  chat?._cleanup()
  unsubscribeEdges?.()
  clearAttentionRegistry()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  vi.useRealTimers()
})
/** The work that the page tells the plugins of, on the session `target` in front. */
function follow(target) {
  setActivePinia(createPinia())
  clearAttentionRegistry()
  const tabs = useTabsStore()
  tabs.byId = {
    a: { kind: "attach", target },
    b: { kind: "attach", target: "other" },
    settings: { kind: "settings" },
  }
  tabs.activeId = "a"
  wrapper = mount(
    defineComponent({ setup: () => ({ context: useWorkContext() }), render: () => null }),
  )
  chat = useChatStore(target)
  chat.tabs = ["alice", "bob", "ch:tasks"]
  chat.activeTab = "alice"
  chat.messagesByTab = { alice: [], bob: [] }
  return tabs
}
const work = () => wrapper.vm.context
const hear = (source, type, more = {}) => chat._onMessage({ source, type, ...more })
/** What becomes of a job of a creature; `more` says where it is from. */
const job = (source, activity_type, job_id, more = {}) =>
  hear(source, "activity", { activity_type, name: "build", job_id, ...more })
const BESIDE = { awaiting_background: true }

it("is about the session in front only", () => {
  const tabs = follow("g")
  hear("alice", "processing_start")
  expect(work()).toMatchObject({ sessionId: "g", status: "running", started: 1 })
  expect(Object.isFrozen(work())).toBe(true)
  tabs.activeId = "settings"
  expect(work()).toBeNull()
  tabs.activeId = "b"
  expect(work()).toMatchObject({ sessionId: "other", status: "idle", started: 0 })
  tabs.activeId = "a"
  expect(work().started).toBe(1)
})

it("runs from the first creature that begins to the last that ends, with their jobs", () => {
  follow("g")
  const edges = []
  unsubscribeEdges = subscribeAttentionEdges((edge) => edges.push(edge.kind))
  const start = (who, more) => () => hear(who, "processing_start", more)
  const end = (who, more) => () => hear(who, "processing_end", more)
  const fails = (who) => () => hear(who, "processing_error")
  const [background, idle] = [{ background: true }, () => hear("alice", "idle")]
  // What is heard; the state, how many times work began, and how many turns were done.
  const steps = [
    [
      "it was at work before the page came",
      () => (chat.processingByTab.alice = true),
      "idle",
      0,
      0,
    ],
    ["alice begins", start("alice"), "running", 1, 0],
    ["bob begins", start("bob"), "running", 1, 0],
    ["alice is done", end("alice"), "running", 1, 1],
    ["bob fails", fails("bob"), "failed", 1, 1],
    ["what was before is told again", start("alice", { replay: true }), "failed", 1, 1],
    ["something is said in a channel", start("ch:tasks"), "failed", 1, 1],
    ["alice is idle", idle, "failed", 1, 1],
    ["alice begins again", start("alice"), "running", 2, 1],
    ["with a job beside", () => job("alice", "tool_start", "one", background), "running", 2, 1],
    ["alice waits for it", end("alice", BESIDE), "running", 2, 1],
    ["and is idle", idle, "running", 2, 1],
    ["her tokens are told", () => job("alice", "token_usage"), "running", 2, 1],
    ["the job is done", () => job("alice", "tool_done", "one"), "ready", 2, 1],
    ["alice takes its result", start("alice"), "running", 3, 1],
    ["and is done", end("alice"), "ready", 3, 2],
    ["alice begins", start("alice"), "running", 4, 2],
    ["her model fails", () => job("alice", "processing_error"), "failed", 4, 2],
    ["alice is done", end("alice"), "failed", 4, 2],
    ["alice begins", start("alice"), "running", 5, 2],
    ["with a job beside", () => job("alice", "tool_start", "two", background), "running", 5, 2],
    ["she fails", fails("alice"), "running", 5, 2],
    ["and waits", end("alice", BESIDE), "running", 5, 2],
    ["the job is done", () => job("alice", "tool_done", "two"), "failed", 5, 2],
    ["alice and bob begin", () => (start("alice")(), start("bob")()), "running", 6, 2],
    ["bob has a job beside", () => job("bob", "tool_start", "three", background), "running", 6, 2],
    ["bob waits for it", end("bob", BESIDE), "running", 6, 2],
    ["alice is done", end("alice"), "running", 6, 3],
    ["bob's job is done", () => job("bob", "tool_done", "three"), "ready", 6, 3],
    [
      "the record says that alice works",
      () => chat._publishWorkSnapshot("alice", true),
      "running",
      6,
      3,
    ],
    ["alice is done", end("alice"), "ready", 6, 4],
  ]
  for (const [what, happens, status, started, completed] of steps) {
    const seen = []
    const stop = subscribeAttention(() => seen.push(work().status))
    happens()
    stop()
    const now = { ...work(), completed: attentionForScope("g").completed }
    expect({ what, ...now }).toMatchObject({ what, status, started, completed })
    expect(work().busy).toBe(status === "running")
    // On the way from work to work it never looks like rest.
    if (status === "running") expect(new Set(seen)).toEqual(new Set(seen.length ? [status] : []))
  }
  expect(edges).toEqual(Array(4).fill("completed"))
})

const ENDS = ["tool_done", "tool_error", "subagent_error"]
it.each(ENDS)("jobs beside end one by one (%s), whichever branch is viewed", (ending) => {
  const seen = [2, 1].map((viewed) => {
    follow(`branch-${viewed}`)
    chat.branchViewByTab = { alice: { 1: viewed } }
    chat._historyLoaded = true
    const at = { turn_index: 1, branch_id: 2 }
    const [good, sub] = [ending === "tool_done", ending === "subagent_error" ? "subagent" : "tool"]
    const states = []
    const then = (count, status) => {
      states.push([chat.runningJobCountForTab("alice"), work().status, work().started])
      expect(states.at(-1)).toEqual([count, status, 1])
    }
    hear("alice", "processing_start", at)
    for (const id of ["first", "last"])
      job("alice", `${sub}_start`, id, { ...at, subagent: "build", background: true })
    if (!good) hear("alice", "processing_error", at)
    hear("alice", "processing_end", { ...at, ...BESIDE })
    hear("alice", "idle", at)
    then(2, "running")
    // An end that is told again, of a job nobody knows, or of another creature.
    for (const flag of ["replay", "history"])
      hear("alice", "processing_end", { ...at, [flag]: true })
    job("alice", "tool_done", "unknown", at)
    job("bob", "tool_done", "first", at)
    then(2, "running")
    const how = { ...at, subagent: "build", interrupted: !good }
    job("alice", ending, "first", how)
    then(1, "running")
    job("alice", ending, "last", how)
    then(0, good ? "ready" : "failed")
    const calls = chat.messagesByTab.alice
      .flatMap((row) => row.parts || [])
      .filter((part) => ["first", "last"].includes(part.jobId))
    const end = good ? "done" : "interrupted"
    expect(calls.map((part) => part.status)).toEqual(viewed === 2 ? [end, end] : [])
    wrapper.unmount()
    chat._cleanup()
    return states
  })
  expect(seen[1]).toEqual(seen[0])
})

it("knows a job whose turn began before the page came", () => {
  follow("g")
  const at = { turn_index: 1, branch_id: 2 }
  job("alice", "tool_start", "one", at)
  expect(work()).toMatchObject({ status: "running", started: 0 })
  job("alice", "tool_done", "one", at)
  expect(work()).toMatchObject({ status: "ready", started: 0 })
})

it.each(["tool", "subagent"])(
  "counts the jobs of older versions, which have no id (%s)",
  (kind) => {
    for (const ending of ["done", "error"]) {
      follow(`old-${kind}-${ending}`)
      const tell = (what, id, who = "alice") =>
        hear(who, "activity", { activity_type: `${kind}_${what}`, id, name: "build" })
      const count = () => chat.runningJobCountForTab("alice")
      tell("start", `${kind}_start_0`)
      tell("start", `${kind}_start_1`)
      tell(ending, `${kind}_${ending}_2`, "bob")
      expect([count(), work().busy]).toEqual([2, true])
      tell(ending, `${kind}_${ending}_3`)
      expect([count(), work().busy]).toEqual([1, true])
      tell(ending, `${kind}_start_0`)
      expect([count(), work().busy]).toEqual([0, false])
      wrapper.unmount()
      chat._cleanup()
    }
  },
)
