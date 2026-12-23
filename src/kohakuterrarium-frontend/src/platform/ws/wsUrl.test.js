import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { useHostsStore } from "@/platform/hosts/hosts"

import { openSocket } from "./wsUrl"

class FakeSocket {
  static opened = []
  constructor(url, protocols) {
    this.url = url
    this.protocols = protocols
    this.readyState = 0
    this.sent = []
    FakeSocket.opened.push(this)
  }
  send(data) {
    this.sent.push(data)
  }
  close(code) {
    this.closedWith = code
  }
}

const settled = () => new Promise((resolve) => setTimeout(resolve, 0))

function remote(fields) {
  const hosts = useHostsStore()
  hosts.activeHostId = hosts.addHost({ name: "far", url: "https://far:8001", ...fields })
}

function answer(status, body = {}) {
  return vi.fn(async () => ({ status, ok: status < 400, json: async () => body }))
}

describe("openSocket", () => {
  beforeEach(() => {
    localStorage.clear()
    setActivePinia(createPinia())
    FakeSocket.opened = []
    vi.stubGlobal("WebSocket", FakeSocket)
  })

  afterEach(() => vi.unstubAllGlobals())

  it("opens at once on the page's own server and on a host without a login", () => {
    vi.stubGlobal("fetch", vi.fn())
    expect(openSocket("/ws/logs", "p")).toBe(FakeSocket.opened[0])
    expect(FakeSocket.opened[0].url).toBe(`ws://${window.location.host}/ws/logs`)
    expect(FakeSocket.opened[0].protocols).toBe("p")
    remote({})
    openSocket("/ws/logs")
    expect(FakeSocket.opened[1].url).toBe("wss://far:8001/ws/logs")
    expect(fetch).not.toHaveBeenCalled()
  })

  it("gets a ticket from the page's own server with the token saved for it", async () => {
    vi.stubGlobal("fetch", answer(200, { ticket: "t" }))
    useHostsStore().updateHost(null, { token: "own-secret" })
    openSocket("/ws/logs")
    await settled()
    const [url, request] = fetch.mock.calls[0]
    expect(url).toBe(`${window.location.origin}/api/auth/socket-ticket`)
    expect(request.headers).toMatchObject({ "X-KT-Host-Token": "own-secret" })
    expect(FakeSocket.opened[0].url).toBe(`ws://${window.location.host}/ws/logs?kt_ticket=t`)
  })

  it("logs in with a ticket and puts no login in the address", async () => {
    vi.stubGlobal("fetch", answer(200, { ticket: "t+1" }))
    remote({ token: "host-secret", userToken: "user-secret", adminToken: "admin-secret" })
    const socket = openSocket("/ws/x?agent=a")
    const seen = []
    socket.onopen = () => seen.push("open")
    socket.onmessage = (event) => seen.push(event.data)
    socket.addEventListener("message", (event) => seen.push(`listener ${event.data}`))
    expect(socket.readyState).toBe(0)
    expect(() => socket.send("early")).toThrow()
    await settled()

    const [url, request] = fetch.mock.calls[0]
    expect(url).toBe("https://far:8001/api/auth/socket-ticket")
    expect(JSON.parse(request.body)).toEqual({ path: "/ws/x?agent=a" })
    expect(request.headers).toMatchObject({
      "X-KT-Host-Token": "host-secret",
      Authorization: "Bearer user-secret",
      "X-Admin-Token": "admin-secret",
    })
    const real = FakeSocket.opened[0]
    expect(real.url).toBe("wss://far:8001/ws/x?agent=a&kt_ticket=t%2B1")

    real.readyState = 1
    real.onopen({})
    real.onmessage({ data: "hello" })
    socket.send("hi")
    socket.close(1000)
    expect(seen).toEqual(["open", "hello", "listener hello"])
    expect([socket.readyState, real.sent, real.closedWith]).toEqual([1, ["hi"], 1000])
  })

  it("gets a ticket with the key of an allowed page", async () => {
    remote({ pageKey: "k" })
    vi.stubGlobal("fetch", answer(200, { ticket: "T" }))
    openSocket("/ws/logs")
    await settled()
    expect(fetch.mock.calls[0][1].headers["X-KT-Page-Key"]).toBe("k")
    expect(FakeSocket.opened[0].url).toBe("wss://far:8001/ws/logs?kt_ticket=T")
  })

  it("falls back to the host token on a host that knows no tickets", async () => {
    vi.stubGlobal("fetch", answer(404))
    remote({ token: "old", userToken: "u" })
    openSocket("/ws/logs")
    await settled()
    expect(FakeSocket.opened[0].url).toBe("wss://far:8001/ws/logs?token=old")
  })

  it.each([
    ["the host refuses", answer(401)],
    ["the host does not answer", vi.fn(async () => Promise.reject(new TypeError("offline")))],
  ])("closes like a failed socket when %s", async (_name, fetching) => {
    vi.stubGlobal("fetch", fetching)
    remote({ userToken: "u" })
    const socket = openSocket("/ws/logs")
    const seen = []
    socket.onerror = () => seen.push("error")
    socket.onclose = (event) => seen.push(event.code)
    await settled()
    expect(seen).toEqual(["error", 1006])
    expect([socket.readyState, FakeSocket.opened]).toEqual([3, []])
  })

  it("opens nothing when it is closed before the ticket arrives", async () => {
    vi.stubGlobal("fetch", answer(200, { ticket: "t" }))
    remote({ userToken: "u" })
    const socket = openSocket("/ws/logs")
    const closed = vi.fn()
    socket.onclose = closed
    socket.close()
    await settled()
    expect(FakeSocket.opened).toEqual([])
    expect(closed).toHaveBeenCalledOnce()
  })
})
