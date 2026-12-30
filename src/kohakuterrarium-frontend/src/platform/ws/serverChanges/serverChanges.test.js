import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/ws/wsUrl", () => ({ openSocket: (path) => new WebSocket(`ws://test${path}`) }))

import { useHostsStore } from "@/platform/hosts/hosts"

import { SERVER_BACK } from "@/platform/pageVersion/pageVersion"

import { SILENCE_MS, hearHidden, watchKind } from "./feed"
import { FULL_REFRESH_MS, SLOW_MS, createChangePoller } from "./poller"
import { useServerChanged } from "./useServerChanged"

const BEAT = 5000

class FakeSocket {
  static all = []
  constructor(url) {
    this.url = url
    this.sent = []
    this.closed = false
    FakeSocket.all.push(this)
  }
  send(text) {
    this.quiet = JSON.parse(text).quiet === true
    this.sent.push(JSON.parse(text).watch)
  }
  close() {
    if (this.closed) return
    this.closed = true
    this.onclose?.()
  }
  say(type, ...kinds) {
    this.tell(type, kinds)
  }
  tell(type, kinds, stamps, run) {
    this.onmessage({ data: JSON.stringify({ type, kinds, stamps, run }) })
  }
  /** Open and accept everything asked for; each kind has the stamp `stamp`, told by `run`. */
  accept(stamp, run) {
    this.onopen()
    const kinds = this.sent.at(-1)
    const stamps = stamp && Object.fromEntries(kinds.map((kind) => [kind, stamp]))
    this.tell("watching", kinds, stamps, run)
  }
}

const last = () => FakeSocket.all.at(-1)
const pass = (ms) => vi.advanceTimersByTimeAsync(ms)

function setVisibility(value) {
  Object.defineProperty(document, "visibilityState", { configurable: true, value })
  document.dispatchEvent(new Event("visibilitychange"))
}

let running = []
function start(kind, callback, opts = { immediate: true }) {
  const poller = createChangePoller(kind, callback, BEAT, opts)
  running.push(poller)
  poller.start()
  return poller
}

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  FakeSocket.all = []
  vi.stubGlobal("WebSocket", FakeSocket)
  vi.useFakeTimers()
  setVisibility("visible")
})

afterEach(async () => {
  running.forEach((poller) => poller.stop())
  running = []
  await pass(0)
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe("a poller with the change feed", () => {
  it("asks at the start, once more when the watch begins, then only on a change", async () => {
    const ask = vi.fn(async () => true)
    start("open_sessions", ask)
    await pass(100)
    expect(last().url).toBe("ws://test/ws/changes")
    last().accept()
    expect(ask).toHaveBeenCalledTimes(1)
    await pass(BEAT)
    expect(ask).toHaveBeenCalledTimes(2)
    last().say("alive")
    await pass(SILENCE_MS - 1000)
    expect(ask).toHaveBeenCalledTimes(2)
    last().say("changed", "open_sessions")
    expect(ask).toHaveBeenCalledTimes(3)
    last().say("changed", "projects")
    await pass(BEAT * 2)
    expect(ask).toHaveBeenCalledTimes(3)
  })

  it("reads everything again after a while although nothing was reported", async () => {
    const ask = vi.fn(async () => true)
    start("projects", ask)
    await pass(0)
    last().accept()
    await pass(BEAT)
    ask.mockClear()
    for (let t = 0; t < FULL_REFRESH_MS; t += 20000) {
      last().say("alive")
      await pass(20000)
    }
    expect(ask).toHaveBeenCalledTimes(1)
    expect(FakeSocket.all).toHaveLength(1)
  })

  it.each([
    ["resolves to false", async () => false],
    ["fails", async () => Promise.reject(new Error("offline"))],
  ])("asks again on the next beat when the read %s", async (_, answer) => {
    const ask = vi.fn(answer)
    start("projects", ask)
    await pass(0)
    last().accept()
    await pass(BEAT)
    ask.mockClear()
    await pass(BEAT)
    expect(ask).toHaveBeenCalledTimes(1)
    ask.mockImplementation(async () => true)
    await pass(BEAT * 3)
    expect(ask).toHaveBeenCalledTimes(2)
  })

  it("does not lose a change reported while a read is in flight", async () => {
    let finish
    const ask = vi.fn(async () => true)
    start("projects", ask)
    await pass(0)
    last().accept()
    await pass(BEAT)
    ask.mockClear()
    ask.mockImplementationOnce(() => new Promise((resolve) => (finish = resolve)))
    last().say("changed", "projects")
    last().say("changed", "projects")
    expect(ask).toHaveBeenCalledTimes(1)
    finish(true)
    // At once, not on the next beat, and once for both.
    await pass(0)
    expect(ask).toHaveBeenCalledTimes(2)
    await pass(2 * BEAT)
    expect(ask).toHaveBeenCalledTimes(2)
  })

  it("reads the first of many changes at once and the others together, the last one too", async () => {
    const ask = vi.fn(async () => true)
    const poller = start("runtime_graph", ask, { spacing: 2000 })
    await pass(0)
    last().accept()
    await pass(BEAT)
    ask.mockClear()
    await pass(2000)
    last().say("changed", "runtime_graph")
    expect(ask).toHaveBeenCalledTimes(1)
    for (let i = 0; i < 9; i++) {
      await pass(200)
      if (i % 2) poller.changed()
      else last().say("changed", "runtime_graph")
    }
    expect(ask).toHaveBeenCalledTimes(1)
    await pass(200)
    expect(ask).toHaveBeenCalledTimes(2)
    last().say("changed", "runtime_graph")
    useHostsStore().activeHostId = "other"
    await pass(0)
    expect(ask).toHaveBeenCalledTimes(3)
  })

  it("shares one socket and names every kind once", async () => {
    start("projects", vi.fn())
    start("projects", vi.fn())
    start("metrics", vi.fn())
    await pass(0)
    expect(FakeSocket.all).toHaveLength(1)
    last().onopen()
    expect(last().sent).toEqual([["projects", "metrics"]])
  })

  it("keeps asking for a kind the server has not read yet, until it joins", async () => {
    const [slow, quick] = [vi.fn(async () => true), vi.fn(async () => true)]
    start("projects", slow)
    start("metrics", quick)
    await pass(0)
    last().onopen()
    last().say("watching", "metrics")
    await pass(2 * BEAT)
    slow.mockClear()
    quick.mockClear()
    await pass(2 * BEAT)
    expect([slow, quick].map((ask) => ask.mock.calls.length)).toEqual([2, 0])
    last().say("watching", "projects", "metrics")
    await pass(BEAT)
    slow.mockClear()
    await pass(4 * BEAT)
    expect([slow, quick].map((ask) => ask.mock.calls.length)).toEqual([0, 0])
  })

  it("follows a kind that changes and reads the new one", async () => {
    let id = "a"
    const ask = vi.fn(async () => true)
    start(() => `session:${id}`, ask)
    await pass(0)
    last().accept()
    await pass(BEAT)
    ask.mockClear()
    id = "b"
    await pass(BEAT)
    expect(ask).toHaveBeenCalledTimes(1)
    expect(last().sent.at(-1)).toEqual(["session:b"])
  })

  it("closes the socket with the last poller", async () => {
    const one = start("projects", vi.fn())
    const two = start("metrics", vi.fn())
    await pass(0)
    last().accept()
    one.stop()
    await pass(0)
    expect(last().closed).toBe(false)
    expect(last().sent.at(-1)).toEqual(["metrics"])
    two.stop()
    await pass(0)
    expect(last().closed).toBe(true)
    await pass(60000)
    expect(FakeSocket.all).toHaveLength(1)
  })
})

describe("a poller without the change feed", () => {
  /** A server that has no such socket: every attempt is refused. */
  class RefusedSocket extends FakeSocket {
    constructor(url) {
      super(url)
      setTimeout(() => this.close(), 10)
    }
  }

  it("keeps its pace for a minute, then asks slowly", async () => {
    vi.stubGlobal("WebSocket", RefusedSocket)
    const ask = vi.fn(async () => true)
    start("projects", ask)
    await pass(55000)
    expect(ask).toHaveBeenCalledTimes(12)
    ask.mockClear()
    await pass(120000)
    expect(ask.mock.calls.length).toBeGreaterThanOrEqual(120000 / SLOW_MS - 1)
    expect(ask.mock.calls.length).toBeLessThanOrEqual(120000 / SLOW_MS + 1)
    expect(FakeSocket.all.length).toBeLessThan(15)
  })

  it("asks slowly too while every request fails", async () => {
    vi.stubGlobal("WebSocket", RefusedSocket)
    const ask = vi.fn(async () => false)
    start("projects", ask)
    await pass(60000)
    ask.mockClear()
    await pass(120000)
    expect(ask.mock.calls.length).toBeLessThanOrEqual(120000 / SLOW_MS + 1)
    expect(ask.mock.calls.length).toBeGreaterThanOrEqual(120000 / SLOW_MS - 1)
  })

  it("asks once for everything when the socket is back", async () => {
    const lists = { projects: vi.fn(async () => true), metrics: vi.fn(async () => true) }
    for (const [kind, ask] of Object.entries(lists)) start(kind, ask)
    await pass(0)
    last().accept()
    await pass(BEAT)
    last().close()
    await pass(1000)
    expect(FakeSocket.all).toHaveLength(2)
    await pass(BEAT * 4)
    Object.values(lists).forEach((ask) => ask.mockClear())
    last().accept()
    await pass(BEAT * 4)
    for (const ask of Object.values(lists)) expect(ask).toHaveBeenCalledTimes(1)
  })

  it("reads the same list again from a server that was started anew, not after a short break", async () => {
    const lists = [vi.fn(), vi.fn()]
    const pages = lists.map((reload, at) =>
      mount({
        setup: () => (useServerChanged([["settings", "packages"][at]], reload), () => null),
      }),
    )
    await pass(0)
    last().accept("a", "monday")
    for (const [run, times] of [
      ["monday", 0],
      ["tuesday", 1],
      ["tuesday", 1],
    ]) {
      last().close()
      await pass(1000)
      last().accept("a", run)
      for (const reload of lists) expect(reload).toHaveBeenCalledTimes(times)
    }
    pages.forEach((page) => page.unmount())
  })

  it("tells the page that the server is back, not that it is there", async () => {
    const back = vi.fn()
    window.addEventListener(SERVER_BACK, back)
    start("projects", vi.fn())
    await pass(0)
    last().accept()
    start("metrics", vi.fn())
    await pass(0)
    last().say("watching", "projects", "metrics")
    const before = back.mock.calls.length
    last().close()
    await pass(1000)
    expect(back).toHaveBeenCalledTimes(before)
    last().accept()
    expect(back).toHaveBeenCalledTimes(before + 1)
    last().say("watching", "projects", "metrics")
    expect(back).toHaveBeenCalledTimes(before + 1)
    window.removeEventListener(SERVER_BACK, back)
  })

  it("treats a silent socket as gone", async () => {
    start("projects", vi.fn())
    await pass(0)
    last().accept()
    await pass(SILENCE_MS + 1500)
    expect(FakeSocket.all[0].closed).toBe(true)
    expect(FakeSocket.all).toHaveLength(2)
  })

  it("watches for a login on another host too", async () => {
    const hosts = useHostsStore()
    hosts.hosts = [{ id: "far", url: "https://far.test", userToken: "token" }]
    hosts.activeHostId = "far"
    const ask = vi.fn(async () => true)
    start("projects", ask)
    await pass(0)
    last().accept()
    await pass(BEAT * 5)
    expect(ask).toHaveBeenCalledTimes(2)
  })
})

describe("visibility and host", () => {
  it("asks nothing and holds no socket while hidden, and catches up on return", async () => {
    const ask = vi.fn(async () => true)
    start("projects", ask)
    await pass(0)
    last().accept()
    await pass(BEAT)
    ask.mockClear()
    setVisibility("hidden")
    expect(last().closed).toBe(true)
    await pass(10 * 60000)
    expect(ask).not.toHaveBeenCalled()
    expect(FakeSocket.all).toHaveLength(1)
    setVisibility("visible")
    expect(FakeSocket.all).toHaveLength(2)
    last().accept()
    expect(ask).toHaveBeenCalledTimes(1)
  })

  it("hears hidden of what it shows outside itself, and of the rest on return", async () => {
    let shown = true
    hearHidden(["open_sessions"], () => shown)
    const [waits, projects] = [vi.fn(async () => true), vi.fn(async () => true)]
    const looks = vi.fn()
    start("projects", projects)
    const stop = watchKind("open_sessions", { watching: waits, changed: looks, down: () => {} })
    await pass(0)
    last().accept("a")
    await pass(BEAT)
    projects.mockClear()
    setVisibility("hidden")
    const line = last()
    expect([line.closed, line.quiet, line.sent.at(-1)]).toEqual([false, true, ["open_sessions"]])
    line.tell("watching", ["open_sessions"], { open_sessions: "a" })
    line.say("changed", "open_sessions")
    expect(looks).toHaveBeenCalledTimes(1)
    await pass(1000)
    setVisibility("visible")
    expect(FakeSocket.all).toHaveLength(1)
    expect([line.quiet, line.sent.at(-1).toSorted()]).toEqual([
      false,
      ["open_sessions", "projects"],
    ])
    line.tell("watching", line.sent.at(-1), { projects: "b" })
    await pass(500)
    expect(projects).toHaveBeenCalledTimes(1)
    shown = false
    setVisibility("hidden")
    expect(line.closed).toBe(true)
    stop()
    hearHidden([], () => false)
  })

  it.each([
    ["the same list", "a", 0],
    ["another list", "b", 1],
  ])("asks after a gap when the server has %s", async (_, stamp, times) => {
    const [ask, take] = [vi.fn(async () => true), vi.fn()]
    start("projects", ask)
    const form = mount({
      render: () => null,
      setup: () => useServerChanged(["settings"], take),
    })
    await pass(0)
    last().accept("a")
    await pass(BEAT)
    ask.mockClear()
    setVisibility("hidden")
    await pass(60000)
    setVisibility("visible")
    await pass(500)
    last().accept(stamp)
    await pass(BEAT * 4)
    expect(ask).toHaveBeenCalledTimes(times)
    expect(take).toHaveBeenCalledTimes(times)
    form.unmount()
  })

  it("reads a list that others fill again when the watch begins, unless it had begun before", async () => {
    const [first, second] = [vi.fn(), vi.fn()]
    const list = (take) =>
      mount({
        render: () => null,
        setup: () => useServerChanged(["pearls"], take, { filled: true }),
      })
    const one = list(first)
    await pass(0)
    last().accept("a")
    expect(first).toHaveBeenCalledTimes(1)
    const two = list(second)
    await pass(BEAT)
    expect([first, second].map((take) => take.mock.calls.length)).toEqual([1, 0])
    last().tell("changed", ["pearls"], { pearls: "b" })
    expect(second).toHaveBeenCalledTimes(1)
    one.unmount()
    two.unmount()
  })

  it("does not take a list for the same that was read while nothing told of changes", async () => {
    const ask = vi.fn(async () => true)
    start("projects", ask)
    await pass(0)
    last().accept("a")
    await pass(BEAT)
    last().close()
    // The list was another one for a moment, and this beat read that.
    await pass(BEAT)
    ask.mockClear()
    last().accept("a")
    await pass(BEAT * 4)
    expect(ask).toHaveBeenCalledTimes(1)
  })

  it("reads a change again that it could not read before the gap", async () => {
    const ask = vi.fn(async () => true)
    start("projects", ask)
    await pass(0)
    last().accept("a")
    await pass(BEAT)
    ask.mockImplementationOnce(async () => false)
    last().tell("changed", ["projects"], { projects: "b" })
    await pass(0)
    setVisibility("hidden")
    ask.mockClear()
    setVisibility("visible")
    last().accept("b")
    await pass(BEAT)
    expect(ask).toHaveBeenCalled()
  })

  it("asks at once when the feed does not come back", async () => {
    const ask = vi.fn(async () => true)
    start("projects", ask)
    await pass(0)
    last().accept("a")
    await pass(BEAT)
    ask.mockClear()
    setVisibility("hidden")
    setVisibility("visible")
    expect(ask).not.toHaveBeenCalled()
    last().close()
    expect(ask).toHaveBeenCalledTimes(1)
  })

  it("opens a new socket for another host and reads its lists at once", async () => {
    const hosts = useHostsStore()
    hosts.hosts = [{ id: "far", url: "https://far.test" }]
    const ask = vi.fn(async () => true)
    start("projects", ask)
    await pass(0)
    last().accept()
    await pass(BEAT)
    ask.mockClear()
    hosts.activeHostId = "far"
    expect(FakeSocket.all[0].closed).toBe(true)
    expect(FakeSocket.all).toHaveLength(2)
    await pass(0)
    expect(ask).toHaveBeenCalledTimes(1)
  })

  it("goes on after the component that started it is gone", async () => {
    const hosts = useHostsStore()
    hosts.hosts = [{ id: "far", url: "https://far.test" }]
    const ask = vi.fn(async () => true)
    const starter = mount({ render: () => null, mounted: () => start("projects", ask) })
    await pass(0)
    starter.unmount()
    ask.mockClear()
    hosts.activeHostId = "far"
    expect(FakeSocket.all).toHaveLength(2)
    await pass(0)
    expect(ask).toHaveBeenCalledTimes(1)
  })

  it("does not read for another host once stopped", async () => {
    const hosts = useHostsStore()
    hosts.hosts = [{ id: "far", url: "https://far.test" }]
    const ask = vi.fn(async () => true)
    const poller = start("projects", ask)
    await pass(0)
    ask.mockClear()
    poller.stop()
    hosts.activeHostId = "far"
    await pass(BEAT)
    expect(ask).not.toHaveBeenCalled()
  })
})
