import { afterEach, beforeEach, expect, it, vi } from "vitest"

import { askingAgain, PATIENCE_MS, PROVEN_MS } from "@/platform/api/deadReads"
import { checkLinks, heardServer, wayDied } from "@/platform/ws/serverSilent"

const server = vi.hoisted(() => ({ answers: null }))
vi.mock("@/platform/hosts/probe", () => ({ isReachable: () => server.answers }))

let sent
/** Sends like a browser with `dead` connections left: these never answer. */
const browser = (dead) =>
  askingAgain((config) => {
    sent.push(config.url)
    if (dead-- <= 0) return Promise.resolve({ data: "here" })
    return new Promise((_, reject) =>
      config.signal?.addEventListener("abort", () => reject(new Error("given up"))),
    )
  })

beforeEach(() => {
  vi.useFakeTimers()
  sent = []
  server.answers = Promise.resolve(true)
})
afterEach(() => vi.useRealTimers())

async function later(ms) {
  await vi.advanceTimersByTimeAsync(ms)
}

it("asks a read again that hangs on dead connections while the server speaks elsewhere", async () => {
  checkLinks()
  const read = browser(2)({ method: "get", url: "/history" })
  for (let i = 0; i < 8; i++) {
    await later(PATIENCE_MS / 2)
    heardServer()
  }
  expect(await read).toEqual({ data: "here" })
  expect(sent).toHaveLength(3)
})

it("asks at once again when a connection has proved dead", async () => {
  const read = browser(1)({ method: "get", url: "/history" })
  wayDied()
  expect(await read).toEqual({ data: "here" })
})

it("waits for a slow server that says nothing at all, and never sends a write twice", async () => {
  checkLinks()
  browser(1)({ method: "get", url: "/slow" })
  await later(PATIENCE_MS * 4)
  expect(sent).toEqual(["/slow"])
  browser(1)({ method: "post", url: "/write" })
  heardServer()
  await later(PATIENCE_MS * 2)
  wayDied()
  await later(0)
  expect(sent.filter((url) => url === "/write")).toHaveLength(1)
})

it("a write waits for a sign of the server while the way is in doubt, and those behind it keep their order", async () => {
  await later(PROVEN_MS * 100)
  const send = browser(0)
  await send({ method: "post", url: "/calm" })
  expect(sent).toEqual(["/calm"])
  let sign
  server.answers = new Promise((resolve) => (sign = resolve))
  checkLinks()
  const writes = ["/one", "/two"].map((url) => send({ method: "put", url }))
  await later(1000)
  expect(sent).toEqual(["/calm"])
  await send({ method: "post", url: "/leaving", keepalive: true })
  expect(sent).toEqual(["/calm", "/leaving"])
  sign(true)
  await Promise.all(writes)
  expect(sent).toEqual(["/calm", "/leaving", "/one", "/two"])
  server.answers = new Promise(() => {})
  await send({ method: "post", url: "/three" })
  expect(sent).toHaveLength(5)
})
