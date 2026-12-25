import { afterEach, describe, expect, it, vi } from "vitest"

import { AGAIN_MS, findHost, isReachable, probeHost } from "@/platform/hosts/probe"
import { stubServers } from "@/platform/hosts/testing/fakeServers"

const URL_A = "http://a:1"
const ANN = { username: "ann" }
const probe = (server, login = {}) => {
  const fetch = stubServers({ [URL_A]: server })
  return probeHost({ url: URL_A, ...login }).then((answer) => ({ ...answer, fetch }))
}
afterEach(() => vi.unstubAllGlobals())

describe("probeHost", () => {
  it("tells the name and version of an open server", async () => {
    const answer = await probe({ name: "studio" })
    expect(answer).toMatchObject({ status: "ok", name: "studio", version: "3.0.0", user: null })
  })

  it("asks for the token, and says when the one sent is wrong", async () => {
    expect(await probe({ token: "t" })).toMatchObject({ status: "token", wrong: false })
    expect(await probe({ token: "t" }, { token: "x" })).toMatchObject({
      status: "token",
      wrong: true,
    })
    const right = await probe({ token: "t" }, { token: "t" })
    expect(right.status).toBe("ok")
    // Before the server is known to be one, it gets no secret.
    expect(right.fetch.mock.calls[0][1].headers).toEqual({})
  })

  it("asks for a login only where accounts are required", async () => {
    const users = { b: ANN }
    expect((await probe({ accounts: "optional" })).status).toBe("ok")
    expect(await probe({ accounts: "required", users })).toMatchObject({
      status: "login",
      wrong: false,
    })
    const known = await probe({ accounts: "required", users }, { userToken: "b" })
    expect(known).toMatchObject({ status: "ok", user: ANN })
  })

  it("tells what the admin token is worth", async () => {
    const worth = async (adminToken) => (await probe({ admin: "a" }, { adminToken })).adminToken
    expect([await worth(""), await worth("x"), await worth("a")]).toEqual([
      "missing",
      "wrong",
      "valid",
    ])
  })

  it("works with a server that does not describe itself", async () => {
    const old = { old: true, accounts: "required", users: { b: ANN } }
    expect(await probe(old, { userToken: "b" })).toMatchObject({ status: "ok", user: ANN })
    expect((await probe(old)).status).toBe("login")
  })

  it("keeps a login apart from a server that stopped answering", async () => {
    const down = { reply: (url) => (url.endsWith("/capabilities") ? caps() : Promise.reject()) }
    const caps = () => ({
      ok: true,
      status: 200,
      json: async () => ({ auth: { multi_user: { enabled: true, mode: "required" } } }),
    })
    expect((await probe(down, { userToken: "b" })).status).toBe("unreachable")
  })

  it("tells nothing there, a gateway without its server, and something else apart", async () => {
    stubServers({})
    expect((await probeHost({ url: URL_A })).status).toBe("unreachable")
    const says = (status, body) => ({
      reply: () => ({ ok: status < 400, status, json: async () => body }),
    })
    expect((await probe(says(502, {}))).status).toBe("unreachable")
    expect((await probe(says(200, { hello: 1 }))).status).toBe("notKt")
    expect((await probe(says(404, {}))).status).toBe("notKt")
  })
})

it("findHost goes on to the next address until a KT server answers", async () => {
  stubServers({
    "http://a": { reply: () => ({ ok: true, status: 200, json: async () => ({}) }) },
    "https://a": { token: "t" },
  })
  expect(await findHost(["http://a", "https://a"], {})).toMatchObject({
    url: "https://a",
    status: "token",
  })
  expect((await findHost(["http://a", "http://none"], {})).status).toBe("unreachable")
})

it("tells a server that does not know this website, and sends it only the key of the page", async () => {
  const pages = { key: "k" }
  expect(await probe({ pages })).toMatchObject({ status: "page", wrong: false })
  const old = await probe({ pages }, { pageKey: "old", token: "t", userToken: "b" })
  expect(old).toMatchObject({ status: "page", wrong: true })
  expect(old.fetch.mock.calls.map((call) => call[1].headers)).toEqual([{ "X-KT-Page-Key": "old" }])
  expect((await probe({ pages }, { pageKey: "k" })).status).toBe("ok")
})

it("a look that hangs on a dead connection is asked again beside it, and the first answer counts", async () => {
  vi.useFakeTimers()
  const given = []
  const answers = [() => new Promise(() => {}), async () => ({ ok: true, json: async () => ({}) })]
  vi.stubGlobal("fetch", (url, { signal }) => (given.push(signal), answers.shift()()))
  const look = isReachable("", 5000)
  await vi.advanceTimersByTimeAsync(AGAIN_MS + 10)
  expect(await look).toBe(true)
  expect(given.map((signal) => signal.aborted)).toEqual([true, false])
  const nobody = vi.fn(
    (url, { signal }) =>
      new Promise((_, reject) => signal.addEventListener("abort", () => reject(new Error("over")))),
  )
  vi.stubGlobal("fetch", nobody)
  const silent = isReachable("", 5000)
  await vi.advanceTimersByTimeAsync(5001)
  expect(await silent).toBe(false)
  const asked = nobody.mock.calls.length
  await vi.advanceTimersByTimeAsync(20000)
  expect(nobody).toHaveBeenCalledTimes(asked)
  vi.useRealTimers()
})
