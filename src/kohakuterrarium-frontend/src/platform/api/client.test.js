// @vitest-environment node
/** The client against a real server on this computer. */

import { createServer } from "node:http"

import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from "vitest"

import http, { createClient, sendByFetch, withParams } from "@/platform/api/client"
import { askingAgain } from "@/platform/api/deadReads"
import { wayDied } from "@/platform/ws/serverSilent"

let server, base, seen, reply

beforeAll(async () => {
  vi.stubGlobal("fetch", fetch.real)
  server = createServer(async (request, response) => {
    const parts = []
    for await (const part of request) parts.push(part)
    const { method, url, headers } = request
    seen.push({ method, url, headers, body: Buffer.concat(parts) })
    reply(response, request)
  })
  await new Promise((done) => server.listen(0, "127.0.0.1", done))
  base = `http://127.0.0.1:${server.address().port}`
})
afterAll(() => {
  server.closeAllConnections()
  server.close()
  vi.unstubAllGlobals()
})
beforeEach(() => {
  seen = []
  reply = (response) => response.end("{}")
})

const answer =
  (status, body, headers = {}) =>
  (response) =>
    response.writeHead(status, headers).end(body)
const failure = (request) =>
  request.then(
    () => null,
    (error) => error,
  )

describe("what is sent", () => {
  const list = new URLSearchParams({ q: "a b" })
  list.append("type", "x")
  list.append("type", "y")
  it.each([
    ["nothing", undefined, "/p"],
    ["only empty values", { a: null, b: undefined }, "/p"],
    ["falsy values", { a: 0, b: false, c: "" }, "/p?a=0&b=false&c="],
    ["a list", { a: [1, null, "x y"], b: [] }, "/p?a%5B%5D=1&a%5B%5D=x+y"],
    ["an object", { a: { b: 1, c: { d: 2 } } }, "/p?a%5Bb%5D=1&a%5Bc%5D%5Bd%5D=2"],
    ["a list of objects", { a: [{ b: 1 }] }, "/p?a%5B0%5D%5Bb%5D=1"],
    ["a date", { a: new Date(0) }, "/p?a=1970-01-01T00%3A00%3A00.000Z"],
    ["signs with a meaning", { a: "1&2=3+4#5%/ä" }, "/p?a=1%262%3D3%2B4%235%25%2F%C3%A4"],
    ["search params", list, "/p?q=a+b&type=x&type=y"],
  ])("params: %s", async (_name, params, url) => {
    await http.get(`${base}/p`, { params })
    expect(seen[0].url).toBe(url)
  })

  it("adds params to an address that has some", () => {
    expect(withParams("/p?confirm=true", { a: 1 })).toBe("/p?confirm=true&a=1")
  })

  const JSON_TYPE = "application/json"
  const zip = { headers: { "Content-Type": "application/zip" } }
  const bytes = new Uint8Array([9, 1, 2, 9]).subarray(1, 3)
  it.each([
    ["an object", { a: "ä" }, {}, JSON_TYPE, '{"a":"ä"}'],
    ["a list", [1], {}, JSON_TYPE, "[1]"],
    ["an object of a named type", {}, { headers: { "content-type": "a/b" } }, "a/b", "{}"],
    ["nothing", undefined, {}, undefined, ""],
    ["null", null, {}, undefined, ""],
    ["a file", new Blob(["PK"], { type: "x/y" }), zip, "application/zip", "PK"],
    ["a buffer", new Uint8Array([1, 2]).buffer, zip, "application/zip", "\x01\x02"],
    ["a part of a buffer", bytes, zip, "application/zip", "\x01\x02"],
  ])("body: %s", async (_name, data, config, type, body) => {
    await http.post(`${base}/p`, data, config)
    expect(seen[0].headers["content-type"]).toBe(type)
    expect(seen[0].body.toString()).toBe(body)
  })

  it("sends a form with the boundary of the browser, whatever type was named", async () => {
    const form = new FormData()
    form.append("file", new Blob(["hello"]), "a.txt")
    await http.post(`${base}/p`, form, { headers: { "Content-Type": "multipart/form-data" } })
    const [, boundary] = /^multipart\/form-data; boundary=(.+)$/.exec(
      seen[0].headers["content-type"],
    )
    expect(seen[0].body.toString()).toContain(boundary)
    expect(seen[0].body.toString()).toContain('filename="a.txt"')
  })

  it.each([
    ["get", (url) => http.get(url), "GET"],
    ["get with a body", (url) => http.request({ method: "GET", url, data: null }), "GET"],
    ["patch", (url) => http.patch(url, {}), "PATCH"],
    ["put", (url) => http.put(url, {}), "PUT"],
    ["delete", (url) => http.delete(url), "DELETE"],
    ["delete with a body", (url) => http.delete(url, { data: { a: 1 } }), "DELETE", '{"a":1}'],
    ["one that outlives the page", (url) => http.delete(url, { keepalive: true }), "DELETE"],
  ])("method: %s", async (_name, ask, method, body) => {
    await ask(`${base}/p`)
    expect(seen[0].method).toBe(method)
    if (body) expect(seen[0].body.toString()).toBe(body)
  })

  it("sends a header whose value no header can carry without those signs", async () => {
    await http.get(base, { headers: { "X-A": " t密碼\n", "X-B": undefined, "X-C": "é" } })
    expect(seen[0].headers["x-a"]).toBe("t")
    expect("x-b" in seen[0].headers).toBe(false)
    expect(seen[0].headers["x-c"]).toBe("é")
    expect(seen[0].headers.accept).toBe("application/json, text/plain, */*")
  })
})

describe("what is answered", () => {
  it.each([
    ["JSON", answer(200, '{"a":1}'), {}, { a: 1 }],
    ["JSON under another type", answer(200, "[1]", { "Content-Type": "text/plain" }), {}, [1]],
    ["a page", answer(200, "<html>"), {}, "<html>"],
    ["nothing", answer(204), {}, ""],
    ["JSON asked for as text", answer(200, '{"a":1}'), { responseType: "text" }, '{"a":1}'],
  ])("data: %s", async (_name, how, config, data) => {
    reply = how
    expect((await http.get(base, config)).data).toEqual(data)
  })

  it("gives bytes as they are, with their type", async () => {
    reply = answer(200, Buffer.from([0, 255, 10]), { "Content-Type": "image/png" })
    const blob = (await http.get(base, { responseType: "blob" })).data
    expect(blob.type).toBe("image/png")
    const buffer = (await http.get(base, { responseType: "arraybuffer" })).data
    for (const got of [await blob.arrayBuffer(), buffer])
      expect([...new Uint8Array(got)]).toEqual([0, 255, 10])
  })

  it("names headers in small letters", async () => {
    reply = answer(202, "{}", { "X-KT-Unanswered-Nodes": "a" })
    const { status, headers } = await http.get(base)
    expect([status, headers["x-kt-unanswered-nodes"]]).toEqual([202, "a"])
  })

  it.each([
    [404, "ERR_BAD_REQUEST"],
    [503, "ERR_BAD_RESPONSE"],
  ])("rejects a %i with what the server said", async (status, code) => {
    reply = answer(status, '{"detail":"why"}', { "X-Auth-Required": "host" })
    const error = await failure(http.post(base, { a: 1 }))
    expect(error).toMatchObject({
      code,
      status,
      message: `Request failed with status code ${status}`,
      response: { status, data: { detail: "why" }, headers: { "x-auth-required": "host" } },
      config: { method: "post", url: base, data: '{"a":1}' },
    })
  })

  it("gives the reason as a Blob to whoever asked for one", async () => {
    reply = answer(403, '{"detail":"why"}')
    const { response } = await failure(http.get(base, { responseType: "blob" }))
    expect(await response.data.text()).toBe('{"detail":"why"}')
  })
})

const silent = () => {}
const stuck = (response) => response.writeHead(200).write("{")
const cut = (response) => {
  response.writeHead(200, { "Content-Length": 9 }).write("{")
  setTimeout(() => response.destroy(), 20)
}

describe("without an answer", () => {
  it.each([
    ["no word before the deadline", silent, { timeout: 60 }, "ECONNABORTED"],
    ["half an answer before the deadline", stuck, { timeout: 60 }, "ECONNABORTED"],
    ["a broken connection", (response) => response.destroy(), {}, "ERR_NETWORK"],
    ["a connection that breaks in the answer", cut, {}, "ERR_NETWORK"],
  ])("%s", async (_name, how, config, code) => {
    reply = how
    const error = await failure(http.get(base, config))
    expect(error.code).toBe(code)
    expect(error.response).toBeUndefined()
  })

  it.each([
    ["before it is sent", (stop) => stop.abort(), silent],
    ["while it waits", (stop) => setTimeout(() => stop.abort(), 30), silent],
    ["while the answer comes", (stop) => setTimeout(() => stop.abort(), 30), stuck],
  ])("is cancelled %s", async (_name, when, how) => {
    reply = how
    const stop = new AbortController()
    const asked = failure(http.get(base, { signal: stop.signal, timeout: 5000 }))
    when(stop)
    expect((await asked).code).toBe("ERR_CANCELED")
  })
})

describe("a client of its own", () => {
  it("sends the changed request, and hands each answer on in turn", async () => {
    const client = createClient({ timeout: 5000 })
    client.interceptors.request.use((config) => {
      config.url = `${base}${config.url}`
      config.headers["X-Own"] = "1"
      return config
    })
    client.interceptors.response.use((got) => ({ ...got, data: [got.data] }))
    client.interceptors.response.use((got) => ({ ...got, data: [got.data, got.config.timeout] }))
    const given = { headers: {}, timeout: undefined }
    expect((await client.get("/a", given)).data).toEqual([[{}], 5000])
    expect(seen[0]).toMatchObject({ url: "/a", headers: { "x-own": "1" } })
    expect(given.headers).toEqual({})
  })

  it("sends a refused request again as it was", async () => {
    const client = createClient()
    client.interceptors.response.use(undefined, (error) => {
      reply = answer(200, '"in"')
      error.config.headers["X-Token"] = "t"
      return client.request(error.config)
    })
    reply = answer(401, "{}")
    const { data } = await client.post(base, { a: 1 }, { params: { b: 2 } })
    expect(data).toBe("in")
    const [first, second] = seen
    expect(second.body.toString()).toBe('{"a":1}')
    expect([second.url, second.headers["content-type"]]).toEqual([
      first.url,
      first.headers["content-type"],
    ])
    expect(second.headers["x-token"]).toBe("t")
  })

  it("asks a read again whose connection died, unless its answer has begun", async () => {
    const client = createClient({ adapter: askingAgain(sendByFetch) })
    reply = silent
    const lost = client.get(base)
    await vi.waitFor(() => expect(seen).toHaveLength(1))
    reply = answer(200, '"here"')
    wayDied()
    expect((await lost).data).toBe("here")

    let end
    reply = (response) => {
      response.writeHead(200).write('"lo')
      end = () => response.end('ng"')
    }
    const begun = client.get(base)
    await vi.waitFor(() => expect(end).toBeTruthy())
    await new Promise((done) => setTimeout(done, 50))
    wayDied()
    end()
    expect((await begun).data).toBe("long")
    expect(seen).toHaveLength(3)
  })
})
