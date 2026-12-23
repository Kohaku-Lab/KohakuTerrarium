import { createPinia, setActivePinia } from "pinia"
import { nextTick } from "vue"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { useChatStore } from "./chat.js"
import { useClusterStore } from "./cluster"
import { useNotificationsStore } from "./notifications"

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
