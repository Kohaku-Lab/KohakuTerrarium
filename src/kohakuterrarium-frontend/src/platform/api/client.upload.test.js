/** An upload that tells how far it is, against a real server on this computer. */

import { createServer } from "node:http"

import { afterAll, beforeAll, expect, it } from "vitest"

import http from "@/platform/api/client"

const OPEN = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "content-type",
  "Access-Control-Expose-Headers": "x-own",
}
const guarded = XMLHttpRequest.prototype.send
const SIZE = 3_000_000
let server, base, reply

beforeAll(async () => {
  XMLHttpRequest.prototype.send = guarded.real
  server = createServer(async (request, response) => {
    let size = 0
    for await (const part of request) size += part.length
    if (request.method === "OPTIONS") response.writeHead(204, OPEN).end()
    else reply(response, { size, type: request.headers["content-type"] })
  })
  await new Promise((done) => server.listen(0, "127.0.0.1", done))
  base = `http://127.0.0.1:${server.address().port}`
})
afterAll(() => {
  XMLHttpRequest.prototype.send = guarded
  server.closeAllConnections()
  server.close()
})

const send = (config) =>
  http.post(base, new Blob([new Uint8Array(SIZE)]), {
    headers: { "Content-Type": "application/zip" },
    onUploadProgress: () => {},
    ...config,
  })

it("tells how much is sent and gives the answer as any request does", async () => {
  reply = (response, got) =>
    response.writeHead(201, { ...OPEN, "X-Own": "a: b" }).end(JSON.stringify(got))
  const told = []
  const answer = await send({ onUploadProgress: (event) => told.push(event) })
  expect(answer).toMatchObject({
    status: 201,
    data: { size: SIZE, type: "application/zip" },
    headers: { "x-own": "a: b" },
  })
  expect(told.at(-1)).toEqual({ loaded: SIZE, total: SIZE, progress: 1 })
})

const say = (status, body) => (response) => response.writeHead(status, OPEN).end(body)
const silent = () => {}
it.each([
  ["a refusal", say(409, '{"detail":"taken"}'), {}, "ERR_BAD_REQUEST", { detail: "taken" }],
  ["the deadline", silent, { timeout: 300 }, "ECONNABORTED"],
  ["a broken connection", (response) => response.destroy(), {}, "ERR_NETWORK"],
])("ends with %s", async (_name, how, config, code, data) => {
  reply = how
  const error = await send(config).catch((err) => err)
  expect(error.code).toBe(code)
  expect(error.response?.data).toEqual(data)
})

it("takes an answer without a body, and is cancelled", async () => {
  reply = say(204)
  expect((await send()).data).toBe("")
  const stop = new AbortController()
  reply = () => stop.abort()
  await expect(send({ signal: stop.signal })).rejects.toMatchObject({ code: "ERR_CANCELED" })
  await expect(send({ signal: stop.signal })).rejects.toMatchObject({ code: "ERR_CANCELED" })
})
