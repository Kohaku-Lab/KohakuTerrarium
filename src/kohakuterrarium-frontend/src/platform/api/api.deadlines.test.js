import { createPinia, setActivePinia } from "pinia"
import { afterEach, describe, expect, it, vi } from "vitest"

import api, { settingsAPI } from "@/platform/api/api"
import {
  GROK_USAGE_TIMEOUT_MS,
  LAB_REQUEST_TIMEOUT_MS,
  LLM_CALL_TIMEOUT_MS,
  SERVER_BOUND_MARGIN_MS,
  SLOW_READ_TIMEOUT_MS,
  mcpProbeTimeout,
  nodeProxiedTimeout,
} from "@/platform/api/apiDeadlines"

const DEFAULT = 30000
const originalAdapter = api.defaults.adapter

afterEach(() => {
  api.defaults.adapter = originalAdapter
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

function captureRequests() {
  const requests = []
  api.defaults.adapter = async (config) => {
    requests.push({ method: config.method, url: config.url, timeout: config.timeout })
    return { data: {}, status: 200, statusText: "OK", headers: {}, config }
  }
  return requests
}

describe("deadline values", () => {
  it("outlast the server-side bounds they are derived from", () => {
    expect(SLOW_READ_TIMEOUT_MS).toBe(120000)
    expect(LLM_CALL_TIMEOUT_MS).toBe(315000)
    expect(LAB_REQUEST_TIMEOUT_MS).toBe(30000)
    expect(nodeProxiedTimeout()).toBe(45000)
    expect(nodeProxiedTimeout(3)).toBe(105000)
    expect(nodeProxiedTimeout()).toBeGreaterThan(LAB_REQUEST_TIMEOUT_MS)
    expect(GROK_USAGE_TIMEOUT_MS).toBeGreaterThan(90000)
  })

  it("derives the MCP test deadline from the advertised probe limit", () => {
    expect(mcpProbeTimeout(25)).toBe(25000 + SERVER_BOUND_MARGIN_MS)
    expect(mcpProbeTimeout(605)).toBe(605000 + SERVER_BOUND_MARGIN_MS)
    expect(mcpProbeTimeout(0.5)).toBe(500 + SERVER_BOUND_MARGIN_MS)
    for (const missing of [null, undefined, 0, -3, "x", Infinity]) {
      expect(mcpProbeTimeout(missing)).toBe(SLOW_READ_TIMEOUT_MS)
    }
  })
})

describe("settings request deadlines", () => {
  it("makes a node-routed call outlast the host's wait on the worker", async () => {
    const requests = captureRequests()
    await settingsAPI.getKeys("w1")
    await settingsAPI.saveKey("openai", "k", "w1")
    await settingsAPI.removeKey("openai", "w1")
    await settingsAPI.getCodexUsage("w1")
    await settingsAPI.getCodexStatus("w1")
    await settingsAPI.codexResetConsume({}, "w1")
    await settingsAPI.getGrokStatus("w1")
    expect(requests.map((r) => r.timeout)).toEqual(Array(7).fill(45000))

    requests.length = 0
    await settingsAPI.getGrokUsage("w1")
    expect(requests.map((r) => r.timeout)).toEqual([GROK_USAGE_TIMEOUT_MS])
  })

  it("keeps the same calls on the default deadline when the host answers itself", async () => {
    const requests = captureRequests()
    await settingsAPI.getKeys()
    await settingsAPI.saveKey("openai", "k", "_host")
    await settingsAPI.removeKey("openai")
    await settingsAPI.getCodexUsage("_host")
    await settingsAPI.getCodexStatus()
    await settingsAPI.codexResetConsume({})
    await settingsAPI.getGrokStatus()
    await settingsAPI.listMCP()
    await settingsAPI.mcpUsage("fs")
    await settingsAPI.getBackends()
    expect(requests.map((r) => r.timeout)).toEqual(Array(10).fill(DEFAULT))

    requests.length = 0
    await settingsAPI.getGrokUsage()
    expect(requests.map((r) => r.timeout)).toEqual([GROK_USAGE_TIMEOUT_MS])
  })
})

describe("a request that takes long", () => {
  // `parts` come two seconds apart, the first with the head of the answer.
  it.each([
    ["never answers", 0, false, 1],
    ["answers for a minute", 30, true, 0],
    ["stops in the middle", 5, false, 1],
    ["stops in a small answer", 1, false, 1, 9],
  ])("has the page look for the server when it %s: %s", async (_name, parts, ends, looks, size) => {
    vi.useFakeTimers()
    setActivePinia(createPinia())
    let line
    let looked = 0
    vi.stubGlobal("fetch", async (url, { signal }) => {
      if (String(url).endsWith("/capabilities")) {
        looked += 1
        return Response.json({})
      }
      const body = new ReadableStream({ start: (controller) => (line = controller) })
      const answer = new Response(body, { headers: size ? { "Content-Length": size } : {} })
      if (parts) return answer
      return new Promise((_, stop) => signal.addEventListener("abort", () => stop(signal)))
    })
    const stop = new AbortController()
    const asked = api
      .get("/files/raw", { responseType: "blob", timeout: 0, signal: stop.signal })
      .then(
        ({ data }) => data.size,
        () => "gone",
      )
    await vi.advanceTimersByTimeAsync(0)
    for (let i = 0; i < parts; i++) {
      line.enqueue(new Uint8Array(3))
      await vi.advanceTimersByTimeAsync(2000)
    }
    if (ends) line.close()
    await vi.advanceTimersByTimeAsync(20_000)
    expect(looked).toBe(looks)
    if (!ends) {
      stop.abort()
      if (line) line.error(new Error("aborted"))
    }
    expect(await asked).toBe(ends ? 3 * parts : "gone")
  })
})
