import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", () => ({ runtimeGraphAPI: { snapshot: vi.fn() } }))
vi.mock("@/platform/ws/wsUrl", () => ({ openSocket: (path) => new WebSocket(`ws://test${path}`) }))

import { runtimeGraphAPI } from "@/platform/api/api"
import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"
import { channelNodeId } from "@/features/graph/model/data/model"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { _resetWaitingForTests } from "@/features/shell/waiting/useWaiting"

import { useGraphLiveStore } from "./live"

class FakeSocket {
  static instances = []
  constructor(url) {
    this.url = url
    this.closed = false
    // The change feed opens its own socket; these tests follow the graph one.
    if (url.endsWith("/ws/runtime/graph")) FakeSocket.instances.push(this)
  }
  close() {
    this.closed = true
    this.onclose?.()
  }
}

const snapshot = {
  version: 1,
  graphs: [
    {
      graph_id: "g1",
      members: [{ node_id: "w1", graph_id: "g1_w1" }],
      creatures: [
        {
          creature_id: "a",
          name: "a",
          running: true,
          send_channels: ["tasks"],
          listen_channels: [],
        },
      ],
      channels: [{ name: "tasks" }],
      output_edges: [],
    },
  ],
}

function deferred() {
  let resolve, reject
  const promise = new Promise((yes, no) => {
    resolve = yes
    reject = no
  })
  return { promise, resolve, reject }
}

function changeRuntime(change) {
  if (change === "user") useAuthStore().sameOriginUser = { id: "new-user" }
  else useHostsStore().activeHostId = "new-host"
  if (change === "host round trip") useHostsStore().activeHostId = null
}

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  _resetWaitingForTests()
  FakeSocket.instances = []
  vi.stubGlobal("WebSocket", FakeSocket)
  vi.useFakeTimers()
  runtimeGraphAPI.snapshot.mockReset()
  runtimeGraphAPI.snapshot.mockResolvedValue(snapshot)
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe("graph live store", () => {
  it("opens one socket for many surfaces and closes it with the last release", async () => {
    const live = useGraphLiveStore()
    live.acquire()
    live.acquire()
    expect(FakeSocket.instances).toHaveLength(1)
    expect(FakeSocket.instances[0].url).toBe("ws://test/ws/runtime/graph")
    FakeSocket.instances[0].onopen()
    FakeSocket.instances[0].onmessage({ data: JSON.stringify({ type: "snapshot", snapshot }) })
    expect(live.model.creatures.map((c) => c.id)).toEqual(["a"])
    expect(runtimeGraphAPI.snapshot).not.toHaveBeenCalled()
    live.release()
    expect(FakeSocket.instances[0].closed).toBe(false)
    live.release()
    expect(FakeSocket.instances[0].closed).toBe(true)
    expect(live.wsStatus).toBe("closed")
  })

  it("reconnects with backoff while a surface still holds the feed", async () => {
    const live = useGraphLiveStore()
    live.acquire()
    const first = FakeSocket.instances[0]
    first.onopen()
    expect(live.wsStatus).toBe("open")
    first.onclose()
    expect(live.wsStatus).toBe("reconnecting")
    // What the lost socket does not tell is read.
    await vi.advanceTimersByTimeAsync(0)
    expect(live.model.creatures.map((c) => c.id)).toEqual(["a"])
    await vi.advanceTimersByTimeAsync(1100)
    expect(FakeSocket.instances).toHaveLength(2)
    live.release()
  })

  it("holds no socket while hidden, and takes one of its own for another host", async () => {
    const live = useGraphLiveStore()
    const look = (value) => {
      Object.defineProperty(document, "visibilityState", { configurable: true, value })
      document.dispatchEvent(new Event("visibilitychange"))
    }
    live.acquire()
    look("hidden")
    expect(FakeSocket.instances[0].closed).toBe(true)
    await vi.advanceTimersByTimeAsync(60_000)
    expect(FakeSocket.instances).toHaveLength(1)
    look("visible")
    expect(FakeSocket.instances).toHaveLength(2)
    changeRuntime("host")
    expect(FakeSocket.instances[1].closed).toBe(true)
    expect(FakeSocket.instances).toHaveLength(3)
    live.release()
  })

  it("reconnects at once after the login it was refused for", async () => {
    const live = useGraphLiveStore()
    live.acquire()
    for (let i = 0; i < 6; i++) {
      FakeSocket.instances.at(-1).onclose()
      await vi.advanceTimersByTimeAsync(10_000)
    }
    const auth = useAuthStore()
    auth.statusByHost = { _same_origin: "login" }
    FakeSocket.instances.at(-1).onclose()
    await vi.advanceTimersByTimeAsync(0)
    const before = FakeSocket.instances.length
    auth.statusByHost = { _same_origin: "ok" }
    await vi.advanceTimersByTimeAsync(0)
    expect(FakeSocket.instances).toHaveLength(before + 1)
    live.release()
  })

  it("records channel messages against the owning session, even from a cluster member graph", async () => {
    const live = useGraphLiveStore()
    live.handleEvent({ type: "snapshot", snapshot })
    live.handleEvent({
      type: "channel_message",
      graph_id: "g1_w1",
      channel: "tasks",
      sender: "a",
      content_preview: "hello",
    })
    const id = channelNodeId("g1", "tasks")
    expect(live.lastMessages[id]).toMatchObject({ sender: "a", preview: "hello", received: 1 })
    expect(live.pulses[id]).toBeGreaterThan(0)
    live.handleEvent({
      type: "channel_message",
      graph_id: "g1",
      channel: "tasks",
      sender: "b",
      content: "second",
    })
    expect(live.lastMessages[id]).toMatchObject({ sender: "b", preview: "second", received: 2 })
  })

  it("coalesces a burst of topology events into one snapshot read", async () => {
    const live = useGraphLiveStore()
    for (const type of [
      "topology_changed",
      "output_wire_added",
      "creature_added",
      "parent_link_changed",
    ])
      live.handleEvent({ type })
    live.handleEvent({ type: "drive_created" })
    expect(runtimeGraphAPI.snapshot).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(200)
    expect(runtimeGraphAPI.snapshot).toHaveBeenCalledTimes(1)
  })

  it("keeps the same snapshot object when a poll returns identical content", async () => {
    const live = useGraphLiveStore()
    await live.refresh()
    const first = live.snapshot
    runtimeGraphAPI.snapshot.mockResolvedValueOnce(JSON.parse(JSON.stringify(snapshot)))
    await live.refresh()
    expect(live.snapshot).toBe(first)
    runtimeGraphAPI.snapshot.mockResolvedValueOnce({ ...snapshot, version: 2 })
    await live.refresh()
    expect(live.snapshot).not.toBe(first)
  })

  it("shows a turn at once and keeps it from an answer that was asked for before it", async () => {
    const live = useGraphLiveStore()
    const other = { ...snapshot.graphs[0].creatures[0], creature_id: "b", name: "b" }
    const [graph] = snapshot.graphs
    const idle = { ...snapshot, graphs: [{ ...graph, creatures: [...graph.creatures, other] }] }
    const seen = () => live.model.creatures.map((c) => c.status)
    const tell = (is_processing, state) =>
      live.handleEvent({
        type: "creature_turn",
        creature_id: "a",
        payload: { is_processing, turn: { state } },
      })
    live.handleEvent({ type: "snapshot", snapshot: idle })
    const kept = live.snapshot.graphs[0].creatures[1]

    const pending = deferred()
    runtimeGraphAPI.snapshot.mockReturnValueOnce(pending.promise)
    const request = live.refresh()
    tell(true, "waiting")
    expect(seen()).toEqual(["busy", "idle"])
    expect(live.snapshot.graphs[0].creatures[1]).toBe(kept)
    pending.resolve(JSON.parse(JSON.stringify(idle)))
    await request
    expect(seen()).toEqual(["busy", "idle"])

    // What is asked for after it is newer than what was told.
    runtimeGraphAPI.snapshot.mockResolvedValueOnce(JSON.parse(JSON.stringify(idle)))
    await live.refresh()
    expect(seen()).toEqual(["idle", "idle"])
    expect(runtimeGraphAPI.snapshot).toHaveBeenCalledTimes(2)
  })

  it("marks those who wait for the user as the list of all that waits has them", async () => {
    const live = useGraphLiveStore()
    const conversations = useConversationsStore()
    const [graph] = snapshot.graphs
    const [creature] = graph.creatures
    const said = { ...creature, turn: { state: "waiting" } }
    const taken = { ...snapshot, graphs: [{ ...graph, creatures: [said] }] }
    live.handleEvent({ type: "snapshot", snapshot: taken })
    const asks = () => live.model.creatures[0].asks
    expect(asks()).toBe(false)
    const row = { id: "r", runtime_id: graph.graph_id, is_live: true, _receivedAt: 5 }
    conversations.rows = [{ ...row, waiting: [creature.name] }]
    expect(asks()).toBe(true)
    conversations.rows = [{ ...row, waiting: [] }]
    expect(asks()).toBe(false)
  })

  it.each(["host", "user", "host round trip"])(
    "does not publish a pending snapshot after a %s change",
    async (change) => {
      const live = useGraphLiveStore()
      const pending = deferred()
      runtimeGraphAPI.snapshot.mockReturnValueOnce(pending.promise)
      const request = live.refresh()
      changeRuntime(change)
      const current = { ...snapshot, version: 2 }
      live.handleEvent({ type: "snapshot", snapshot: current })
      live.error = "current runtime error"
      pending.resolve({ ...snapshot, version: 3 })
      await request
      expect(live.snapshot).toEqual(current)
      expect(live.error).toBe("current runtime error")
    },
  )

  it.each(["host", "user", "host round trip"])(
    "starts an independent refresh after a %s change and retains its pending state",
    async (change) => {
      const live = useGraphLiveStore()
      const old = deferred()
      const current = deferred()
      runtimeGraphAPI.snapshot.mockReturnValueOnce(old.promise).mockReturnValueOnce(current.promise)
      const previous = live.refresh()
      changeRuntime(change)
      const request = live.refresh()
      const shared = live.refresh()
      expect(runtimeGraphAPI.snapshot).toHaveBeenCalledTimes(2)
      old.reject(new Error("old runtime failed"))
      await previous
      expect(live.error).toBe("")
      expect(live.loading).toBe(true)
      const coalesced = live.refresh()
      expect(runtimeGraphAPI.snapshot).toHaveBeenCalledTimes(2)
      current.resolve({ ...snapshot, version: 2 })
      await Promise.all([request, shared, coalesced])
      expect(live.snapshot.version).toBe(2)
      expect(live.error).toBe("")
      expect(live.loading).toBe(false)
    },
  )

  it("clears old graph metadata on runtime change and permits identical new content to publish", async () => {
    const live = useGraphLiveStore()
    await live.refresh()
    live.handleEvent({
      type: "channel_message",
      graph_id: "g1",
      channel: "tasks",
      content: "old message",
    })
    changeRuntime("host")
    expect(live.snapshot).toBeNull()
    expect(live.error).toBe("")
    expect(live.loading).toBe(false)
    expect(live.lastMessages).toEqual({})
    expect(live.pulses).toEqual({})
    await live.refresh()
    expect(live.model.creatures.map((c) => c.id)).toEqual(["a"])
  })

  it("keeps the previous snapshot and reports the error when a read fails", async () => {
    const live = useGraphLiveStore()
    await live.refresh()
    runtimeGraphAPI.snapshot.mockRejectedValueOnce(new Error("down"))
    await live.refresh()
    expect(live.error).toBe("down")
    expect(live.model.creatures).toHaveLength(1)

    // The connection tells the state again.
    live.handleEvent({ type: "snapshot", snapshot })
    expect(live.error).toBe("")
  })
})
