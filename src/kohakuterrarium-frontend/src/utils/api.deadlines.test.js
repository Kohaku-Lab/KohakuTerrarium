import { afterEach, describe, expect, it } from "vitest"

import api, { nodesAPI, registryAPI, sessionAPI, settingsAPI } from "@/utils/api"
import {
  CODEX_LOGIN_TIMEOUT_MS,
  GROK_USAGE_TIMEOUT_MS,
  LAB_REQUEST_TIMEOUT_MS,
  LLM_CALL_TIMEOUT_MS,
  SERVER_BOUND_MARGIN_MS,
  SLOW_READ_TIMEOUT_MS,
  mcpProbeTimeout,
  nodeProxiedTimeout,
} from "@/utils/apiDeadlines"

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
    expect(nodeProxiedTimeout(1, CODEX_LOGIN_TIMEOUT_MS)).toBe(315000)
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

describe("session request deadlines", () => {
  it("gives whole-log reads the slow-read deadline", async () => {
    const requests = captureRequests()
    await sessionAPI.getSummary("s1", "alice")
    await sessionAPI.getTurns("s1")
    await sessionAPI.getDiff("s1", "s2")
    await sessionAPI.getTimeline("s1")
    await sessionAPI.getEvents("s1")
    await sessionAPI.searchMemory("s1", { q: "x" })
    expect(requests).toEqual([
      { method: "get", url: "/api/sessions/s1/summary", timeout: SLOW_READ_TIMEOUT_MS },
      { method: "get", url: "/api/sessions/s1/turns", timeout: SLOW_READ_TIMEOUT_MS },
      { method: "get", url: "/api/sessions/s1/diff", timeout: SLOW_READ_TIMEOUT_MS },
      { method: "get", url: "/api/sessions/s1/timeline", timeout: SLOW_READ_TIMEOUT_MS },
      { method: "get", url: "/api/sessions/s1/events", timeout: SLOW_READ_TIMEOUT_MS },
      { method: "get", url: "/api/sessions/s1/memory/search", timeout: SLOW_READ_TIMEOUT_MS },
    ])
  })

  it("gives the list the slow-read deadline only when it reconciles files", async () => {
    const requests = captureRequests()
    await sessionAPI.list({ refresh: true })
    await sessionAPI.list()
    await sessionAPI.list({ search: "x" })
    expect(requests.map((r) => r.timeout)).toEqual([SLOW_READ_TIMEOUT_MS, DEFAULT, DEFAULT])
  })

  it("gives a summary rewrite the LLM-call deadline", async () => {
    const requests = captureRequests()
    await sessionAPI.refreshSummary("s1")
    expect(requests).toEqual([
      { method: "post", url: "/api/sessions/s1/summary/refresh", timeout: LLM_CALL_TIMEOUT_MS },
    ])
  })

  it("keeps the default deadline for quick session requests", async () => {
    const requests = captureRequests()
    await sessionAPI.getTree("s1")
    await sessionAPI.getExchanges("s1")
    await sessionAPI.setTitle("s1", "name")
    await sessionAPI.setSummaryText("s1", "text")
    await sessionAPI.getMemoryStatus("s1")
    expect(requests).toHaveLength(5)
    expect(requests.every((r) => r.timeout === DEFAULT)).toBe(true)
    expect(api.defaults.timeout).toBe(DEFAULT)
  })
})

describe("settings request deadlines", () => {
  it("gives model discovery the LLM-call deadline with and without a refresh", async () => {
    const requests = captureRequests()
    await settingsAPI.discoverModels("openai")
    await settingsAPI.discoverModels("openai", { refresh: true })
    await settingsAPI.discoverModels("openai", { revalidate: true })
    expect(requests.map((r) => r.timeout)).toEqual([
      LLM_CALL_TIMEOUT_MS,
      LLM_CALL_TIMEOUT_MS,
      LLM_CALL_TIMEOUT_MS,
    ])
  })

  it("makes the MCP test outlast the server's own probe limit", async () => {
    const requests = captureRequests()
    await settingsAPI.testMCP("fs", 25)
    await settingsAPI.testMCP("slow", 125)
    await settingsAPI.testMCP("old-server")
    expect(requests).toEqual([
      { method: "post", url: "/api/settings/mcp/fs/test", timeout: 40000 },
      { method: "post", url: "/api/settings/mcp/slow/test", timeout: 140000 },
      { method: "post", url: "/api/settings/mcp/old-server/test", timeout: SLOW_READ_TIMEOUT_MS },
    ])
  })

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
    await settingsAPI.codexLogin("w1")
    await settingsAPI.getGrokUsage("w1")
    expect(requests.map((r) => r.timeout)).toEqual([315000, GROK_USAGE_TIMEOUT_MS])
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
    await settingsAPI.codexLogin()
    await settingsAPI.getGrokUsage()
    expect(requests.map((r) => r.timeout)).toEqual([CODEX_LOGIN_TIMEOUT_MS, GROK_USAGE_TIMEOUT_MS])
  })
})

describe("node and registry request deadlines", () => {
  it("makes node routes outlast every worker request the host makes", async () => {
    const requests = captureRequests()
    await nodesAPI.list()
    await nodesAPI.status("w 1")
    await nodesAPI.deployCreature("w1", "/tmp/creature")
    expect(requests).toEqual([
      { method: "get", url: "/api/nodes", timeout: 45000 },
      { method: "get", url: "/api/nodes/w%201/status", timeout: 105000 },
      { method: "post", url: "/api/nodes/w1/deploy/creature", timeout: 45000 },
    ])
  })

  it("gives uninstall the slow-read deadline and leaves registry lists alone", async () => {
    const requests = captureRequests()
    await registryAPI.uninstall("pack")
    await registryAPI.listLocal()
    await registryAPI.listRemote()
    await registryAPI.listExtensions()
    expect(requests.map((r) => r.timeout)).toEqual([
      SLOW_READ_TIMEOUT_MS,
      DEFAULT,
      DEFAULT,
      DEFAULT,
    ])
  })
})
