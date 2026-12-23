import { createPinia, setActivePinia } from "pinia"
import { nextTick } from "vue"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { useChatStore } from "./chat.js"
import { useClusterStore } from "./cluster"
import { useNotificationsStore } from "./notifications"
import { workForScope } from "./attention"

vi.mock("@/utils/api", async (original) => {
  const actual = await original()
  const input = { sendInput: vi.fn(), waitingInput: vi.fn(), withdrawInput: vi.fn() }
  return { ...actual, terrariumAPI: { ...actual.terrariumAPI, ...input } }
})
import { terrariumAPI } from "@/utils/api"

const LOST = { code: 1012, reason: "node lost" }

let sockets
let chat
let cluster
let opens

/** Open a socket the way a session does, reconnecting to the same place. */
function connect() {
  chat._openWs({
    generation: chat._instanceGeneration,
    path: "/ws/chat",
    onOpen: () => (opens += 1),
    reconnect: connect,
  })
}

const last = () => sockets.at(-1)

/** The server takes the connection and ends it at once. */
function refuse(event = LOST) {
  last().onopen()
  last().onclose(event)
}

/** Wait until the next attempt, and say how long that took. */
function untilNext() {
  const before = sockets.length
  for (let waited = 100; waited <= 20_000; waited += 100) {
    vi.advanceTimersByTime(100)
    if (sockets.length > before) return waited
  }
  return null
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.useFakeTimers()
  sockets = []
  opens = 0
  vi.stubGlobal(
    "WebSocket",
    class {
      static OPEN = 1
      get readyState() {
        return chat.wsStatus === "open" ? 1 : 3
      }
      constructor() {
        this.close = vi.fn()
        this.send = vi.fn()
        sockets.push(this)
      }
    },
  )
  chat = useChatStore()
  cluster = useClusterStore()
  cluster.markSiteOffline = vi.fn()
  cluster.$patch({ mode: "lab-host", connected: ["desk"], away: [], silent: [] })
  chat._instanceId = chat._instanceGraphId = "graph_1"
  chat.sessionInfo = { ...chat.sessionInfo, homeNode: "desk" }
})

afterEach(() => {
  chat._cancelReconnect()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const toasts = () => useNotificationsStore().history.length

describe("chat of a session whose machine leaves", () => {
  it("waits longer each time and tells it once", () => {
    connect()
    const waits = []
    for (let i = 0; i < 7; i++) {
      refuse()
      waits.push(untilNext())
    }
    expect(waits).toEqual([500, 1000, 2000, 4000, 8000, 10_000, 10_000])
    expect(toasts()).toBe(1)
  })

  it("starts over after a frame or a connection that lasted", () => {
    connect()
    refuse()
    untilNext()
    refuse()
    untilNext()
    last().onopen()
    last().onmessage({ data: JSON.stringify({ type: "error", content: "no creature" }) })
    last().onclose(LOST)
    expect(untilNext()).toBe(2000)

    last().onopen()
    last().onmessage({ data: JSON.stringify({ type: "idle", source: "" }) })
    last().onclose(LOST)
    expect(untilNext()).toBe(500)
    expect(toasts()).toBe(2)

    refuse()
    untilNext()
    last().onopen()
    vi.advanceTimersByTime(5000)
    last().onclose(LOST)
    expect(untilNext()).toBe(500)
  })

  it.each([
    ["away", { connected: [], away: [{ nodeId: "desk", since: 1, sessions: ["graph_1"] }] }],
    ["silent", { silent: ["desk"] }],
  ])(
    "says nothing about a machine the page shows as %s, and is back with it",
    async (_n, state) => {
      cluster.$patch(state)
      connect()
      for (let i = 0; i < 5; i++) {
        refuse()
        untilNext()
      }
      refuse()
      expect(toasts()).toBe(0)

      const before = sockets.length
      cluster.$patch({ connected: ["desk"], away: [], silent: [] })
      await nextTick()
      expect(sockets).toHaveLength(before + 1)
      last().onopen()
      vi.advanceTimersByTime(20_000)
      expect(sockets).toHaveLength(before + 1)
      expect(opens).toBe(7)
    },
  )

  it("does not blame the machine for another end of the connection", () => {
    connect()
    refuse({ code: 1000, reason: "" })
    refuse({ code: 1006, reason: "" })
    expect(toasts()).toBe(0)
    expect(cluster.markSiteOffline).not.toHaveBeenCalled()
  })

  it("reconnects no more once the session is left", async () => {
    cluster.$patch({ connected: [], silent: ["desk"] })
    connect()
    refuse()
    const before = sockets.length
    chat._cleanup()
    cluster.$patch({ connected: ["desk"], silent: [] })
    await nextTick()
    vi.advanceTimersByTime(20_000)
    expect(sockets).toHaveLength(before)
  })
})

describe("a session while its machine is away", () => {
  const AWAY = { connected: [], away: [{ nodeId: "desk", since: 1, sessions: ["graph_1"] }] }
  const HERE = { connected: ["desk"], away: [], silent: [] }
  const HOUR = 3600
  const flush = () => vi.advanceTimersByTimeAsync(0)
  const queue = () => chat.queuedMessagesByTab.alice || []
  const texts = () => chat.messagesByTab.alice.map((m) => m.content)
  const frame = (data) =>
    last().onmessage({ data: JSON.stringify({ source: "alice", ts: 1, ...data }) })
  let held

  beforeEach(() => {
    held = []
    terrariumAPI.sendInput.mockReset().mockImplementation(async (_sid, _name, input) => {
      const waiting = { event_id: input.event_id, machine: "desk", seconds_left: HOUR }
      held.push(waiting)
      return { waiting }
    })
    terrariumAPI.waitingInput.mockReset().mockImplementation(async () => ({ inputs: [...held] }))
    terrariumAPI.withdrawInput.mockReset().mockResolvedValue({ withdrawn: true })
    chat.tabs = ["alice"]
    chat.activeTab = "alice"
    chat.messagesByTab = { alice: [] }
    chat._historyLoaded = true
    chat._resyncHistory = vi.fn().mockResolvedValue(true)
  })

  /** The creature works on a call, then its machine leaves. */
  async function leave() {
    connect()
    last().onopen()
    chat._historyLoaded = true
    frame({ type: "processing_start" })
    frame({ type: "text", content: "Let me see" })
    frame({ type: "activity", activity_type: "tool_start", name: "bash", job_id: "j1", id: "j1" })
    expect(chat.processingByTab.alice).toBe(true)
    expect(Object.keys(chat.runningJobs)).toEqual(["j1"])
    expect(chat._jobTimer).not.toBeNull()
    expect(chat.awayMachine).toBe("")
    expect(workForScope("default").busy).toBe(true)
    last().onclose(LOST)
    cluster.$patch(AWAY)
    await flush()
  }

  it("shows nothing as running, and does so again once the machine is back", async () => {
    await leave()
    expect(chat.awayMachine).toBe("desk")
    expect(chat.processingByTab.alice).toBeFalsy()
    expect(chat.runningJobs).toEqual({})
    expect(chat._jobTimer).toBeNull()
    expect(chat.messagesByTab.alice.at(-1)._streaming).toBe(false)
    expect(workForScope("default")).toMatchObject({ busy: false, completed: 0 })

    // The saved history knows the call as open; it does not run here.
    chat._restoreRunningState("alice", { j1: { name: "bash", startedAt: 1 } })
    expect(chat.runningJobs).toEqual({})
    // So does an answer that was under way when the machine left.
    chat.processingByTab.alice = true
    chat._publishWorkSnapshot("alice", true)
    expect(chat.processingByTab.alice).toBe(false)
    expect(workForScope("default").busy).toBe(false)

    // A connection that the server ends at once is no sign of the machine.
    refuse()
    await flush()
    expect(chat.awayMachine).toBe("desk")

    cluster.$patch(HERE)
    await flush()
    last().onopen()
    chat._historyLoaded = true
    frame({ type: "processing_start" })
    expect(chat.processingByTab.alice).toBe(true)
  })

  it("keeps what is typed until the machine is back, then shows it as a turn", async () => {
    await leave()
    await chat.send("Go on with this", { tab: "alice" })
    const [sid, name, input] = terrariumAPI.sendInput.mock.calls[0]
    expect([sid, name]).toEqual(["graph_1", "alice"])
    expect(input.content).toEqual([{ type: "text", text: "Go on with this" }])
    expect(queue()).toMatchObject([{ eventId: input.event_id, waitsFor: "desk" }])
    expect(chat.processingByTab.alice).toBeFalsy()

    cluster.$patch(HERE)
    await flush()
    last().onopen()
    chat._historyLoaded = true
    held = []
    frame({ type: "user_input", content: "Go on with this", pending_id: input.event_id })
    expect(queue()).toEqual([])
    expect(texts().at(-1)).toBe("Go on with this")
  })

  it("becomes an ordinary queued message when the creature is still at work", async () => {
    await leave()
    await chat.send("And this", { tab: "alice" })
    const { event_id: id } = terrariumAPI.sendInput.mock.calls[0][2]
    cluster.$patch(HERE)
    await flush()
    last().onopen()
    chat._historyLoaded = true
    frame({ type: "processing_start" })
    expect(queue()).toMatchObject([{ waitsFor: "desk" }])
    frame({ type: "user_input", content: "And this", pending_id: id })
    expect(queue()).toHaveLength(1)
    expect(queue()[0].waitsFor).toBeUndefined()
    expect(texts()).not.toContain("And this")
  })

  it("drops a message that arrived before the page was back, and names one that was lost", async () => {
    await leave()
    await chat.send("arrived", { tab: "alice" })
    await chat.send("lost", { tab: "alice" })
    const [first] = queue()
    held = []
    chat._resyncHistory = vi.fn(async () => {
      chat.messagesByTab.alice = [{ id: "u", role: "user", eventId: first.eventId, content: "x" }]
      return true
    })
    cluster.$patch(HERE)
    await flush()
    last().onopen()
    frame({ type: "idle" })
    chat._flushWsBuffer(chat._instanceGeneration)
    await flush()
    expect(queue()).toMatchObject([{ content: "lost", undelivered: true }])
    expect(await chat.cancelQueuedMessage("alice", queue()[0].eventId)).toBe(true)
    expect(terrariumAPI.withdrawInput).not.toHaveBeenCalled()
    expect(queue()).toEqual([])
  })

  it("says so when the machine stays away longer than the server keeps a message", async () => {
    await leave()
    await chat.send("too long", { tab: "alice" })
    held = []
    await vi.advanceTimersByTimeAsync((HOUR - 60) * 1000)
    expect(queue()[0].undelivered).toBeUndefined()
    await vi.advanceTimersByTimeAsync(120_000)
    expect(queue()[0].undelivered).toBe(true)
  })

  it("takes a waiting message back unless it is on its way", async () => {
    await leave()
    await chat.send("never mind", { tab: "alice" })
    const { eventId } = queue()[0]
    terrariumAPI.withdrawInput.mockResolvedValueOnce({ withdrawn: false })
    expect(await chat.cancelQueuedMessage("alice", eventId)).toBe(false)
    expect(queue()).toMatchObject([{ cancelling: false }])
    expect(await chat.cancelQueuedMessage("alice", eventId)).toBe(true)
    expect(terrariumAPI.withdrawInput).toHaveBeenLastCalledWith("graph_1", "alice", eventId)
    expect(queue()).toEqual([])
  })

  it("still refuses to send when only the connection is gone", async () => {
    connect()
    last().onopen()
    last().onclose({ code: 1006, reason: "" })
    await expect(chat.send("hello", { tab: "alice" })).rejects.toThrow("not connected")
    expect(terrariumAPI.sendInput).not.toHaveBeenCalled()
  })
})
