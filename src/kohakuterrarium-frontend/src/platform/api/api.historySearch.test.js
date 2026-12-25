import { afterEach, describe, expect, it } from "vitest"

import api, { sessionAPI } from "@/platform/api/api"
import { withParams } from "@/platform/api/client"

const originalAdapter = api.defaults.adapter

afterEach(() => {
  api.defaults.adapter = originalAdapter
})

/** Answer the requests with ``answers`` in turn; returns what was sent. */
function serve(...answers) {
  const sent = []
  api.defaults.adapter = async (config) => {
    sent.push(`${config.method} ${config.url}`)
    const { status = 200, data } = answers.shift()
    const response = { data, status, statusText: "", headers: {}, config }
    if (status < 400) return response
    throw Object.assign(new Error(String(status)), { config, response })
  }
  return sent
}

const UNKNOWN_ROUTE = [
  ["no such route", { status: 404, data: { detail: "Not Found" } }],
  ["no such method", { status: 405, data: { detail: "Method Not Allowed" } }],
  ["the page itself", { data: "<!doctype html>" }],
]

const REQUESTS = [
  ["searchHistory", { q: "x" }, "get", "/search", "/memory/search"],
  ["getIndexStatus", undefined, "get", "/search/status", "/memory/status"],
  ["buildIndex", {}, "post", "/search/build", "/memory/build"],
]

describe.each(REQUESTS)("%s", (call, body, method, path, former) => {
  it.each(UNKNOWN_ROUTE)("asks an older server at the former path: %s", async (_, answer) => {
    const sent = serve(answer, { data: { ok: 1 } })
    expect(await sessionAPI[call]("s1", body)).toEqual({ ok: 1 })
    expect(sent).toEqual([
      `${method} /api/sessions/s1${path}`,
      `${method} /api/sessions/s1${former}`,
    ])
  })

  it("asks once when the server knows the path", async () => {
    const sent = serve({ data: { ok: 1 } })
    expect(await sessionAPI[call]("s1", body)).toEqual({ ok: 1 })
    expect(sent).toHaveLength(1)
  })

  it("reports a missing session after one request", async () => {
    const sent = serve({ status: 404, data: { detail: "Session not found: s1" } })
    await expect(sessionAPI[call]("s1", body)).rejects.toThrow("Session not found: s1")
    expect(sent).toHaveLength(1)
  })
})

it("sends each event type as its own parameter", async () => {
  let sent
  api.defaults.adapter = async (config) => {
    sent = withParams(config.url, config.params)
    return { data: {}, status: 200, statusText: "", headers: {}, config }
  }
  await sessionAPI.searchHistory("s1", { q: "a b", agent: "x", types: ["user", "text"] })
  expect(sent).toContain("/search?q=a+b&mode=auto&k=10&agent=x&type=user&type=text")
})
