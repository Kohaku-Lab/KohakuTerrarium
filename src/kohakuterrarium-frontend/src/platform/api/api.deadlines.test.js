import { afterEach, describe, expect, it } from "vitest"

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
