import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import api, {
  OPERATION_PAUSE_MS,
  OPERATION_POLL_MS,
  agentAPI,
  sessionAPI,
} from "@/platform/api/api"
import { resumeLabel, resumeNote, resumeProgress } from "@/platform/api/resumeProgress"

const originalAdapter = api.defaults.adapter

/** Answer each request with the next scripted response; a function may throw. */
function script(responses) {
  const requests = []
  api.defaults.adapter = async (config) => {
    requests.push({
      method: config.method,
      url: config.url,
      params: config.params,
      timeout: config.timeout,
    })
    const next = responses.shift()
    if (typeof next === "function") return next(config)
    return { data: next.data, status: next.status, statusText: "", headers: {}, config }
  }
  return requests
}

const running = (phase, done = null, total = null) => ({
  status: 202,
  data: { status: "running", operation: "op1", phase, done, total },
})

beforeEach(() => vi.useFakeTimers())
afterEach(() => {
  vi.useRealTimers()
  api.defaults.adapter = originalAdapter
})

describe("sessionAPI.resume", () => {
  it("returns a quick resume from the first request, with no deadline on it", async () => {
    const requests = script([{ status: 200, data: { instance_id: "sid" } }])
    await expect(sessionAPI.resume("s1")).resolves.toEqual({ instance_id: "sid" })
    expect(requests).toEqual([
      { method: "post", url: "/api/sessions/s1/resume", params: { wait: false }, timeout: 0 },
    ])
    expect(resumeProgress.s1).toBeUndefined()
  })

  it("follows a long resume by its operation and reports each step", async () => {
    const requests = script([
      running("copying"),
      running("migrating", 50, 200),
      running("loading"),
      { status: 200, data: { instance_id: "sid" } },
    ])
    const seen = []
    const t = (key) => ({ "sessions.resumePhase.migrating": "Migrating" })[key] || key
    const result = sessionAPI.resume("s1", {
      onProgress: (status) => seen.push([status.phase, resumeLabel(t, "s1"), resumeNote(t, "s1")]),
    })
    await vi.advanceTimersByTimeAsync(OPERATION_PAUSE_MS)
    expect(resumeProgress.s1).toMatchObject({ phase: "migrating", done: 50, total: 200 })
    await vi.advanceTimersByTimeAsync(OPERATION_PAUSE_MS * 2)
    await expect(result).resolves.toEqual({ instance_id: "sid" })
    // An unknown phase falls back to the plain label; a counted one shows its share.
    // Why it takes long is said from the second answer on, until the session is there.
    expect(seen).toEqual([
      ["copying", "sessions.resuming", ""],
      ["migrating", "Migrating 25%", "sessions.resumeConverts"],
      ["loading", "sessions.resuming", "sessions.resumeConverts"],
    ])
    expect(requests.slice(1).map((request) => request.params)).toEqual([
      { operation: "op1" },
      { operation: "op1" },
      { operation: "op1" },
    ])
    expect(resumeProgress.s1).toBeUndefined()
  })

  it("rides out a dropped read and still delivers the resume's own failure", async () => {
    const dropped = () => {
      throw Object.assign(new Error("Network Error"), { code: "ERR_NETWORK" })
    }
    const refused = (config) => {
      throw Object.assign(new Error("conflict"), {
        config,
        response: { status: 409, data: { detail: "workspace is gone" } },
      })
    }
    script([running("loading"), dropped, running("loading"), refused])
    const result = sessionAPI.resume("s1")
    const outcome = expect(result).rejects.toMatchObject({
      response: { status: 409, data: { detail: "workspace is gone" } },
    })
    await vi.advanceTimersByTimeAsync(OPERATION_POLL_MS * 3)
    await outcome
    expect(resumeProgress.s1).toBeUndefined()
  })

  it("gives up when the server stays unreachable", async () => {
    const dropped = () => {
      throw Object.assign(new Error("Network Error"), { code: "ERR_NETWORK" })
    }
    const requests = script([running("loading"), ...Array(6).fill(dropped)])
    const outcome = expect(sessionAPI.resume("s1")).rejects.toThrow("The server cannot be reached.")
    await vi.advanceTimersByTimeAsync(OPERATION_POLL_MS * 7)
    await outcome
    expect(requests).toHaveLength(7)
  })
})

describe("requests that may outlast one response", () => {
  it("follows a slow delete to its result instead of timing out", async () => {
    const requests = script([
      { status: 202, data: { status: "running", operation: "op9", phase: "starting" } },
      { status: 200, data: { status: "deleted" } },
    ])
    const result = sessionAPI.delete("s1", { artifacts: true })
    await vi.advanceTimersByTimeAsync(OPERATION_POLL_MS)
    await result
    expect(requests).toEqual([
      {
        method: "delete",
        url: "/api/sessions/s1",
        params: { artifacts: true, team: true, wait: false },
        timeout: 0,
      },
      {
        method: "delete",
        url: "/api/sessions/s1",
        params: { artifacts: true, team: true, operation: "op9" },
        timeout: 30000,
      },
    ])
  })

  it("starts an agent once and reports the server's refusal", async () => {
    const refused = (config) => {
      throw Object.assign(new Error("bad"), {
        config,
        response: { status: 400, data: { detail: "no such config" } },
      })
    }
    const requests = script([
      { status: 202, data: { status: "running", operation: "op3", phase: "starting" } },
      refused,
    ])
    const outcome = expect(agentAPI.create("cfg", "/tmp")).rejects.toMatchObject({
      response: { status: 400 },
    })
    await vi.advanceTimersByTimeAsync(OPERATION_POLL_MS)
    await outcome
    expect(requests.map((request) => [request.method, request.params])).toEqual([
      ["post", { wait: false }],
      ["post", { operation: "op3" }],
    ])
  })

  it("leaves a quick request on the default deadline", async () => {
    const requests = script([{ status: 200, data: {} }])
    await sessionAPI.getActive("s1")
    expect(requests[0].timeout).toBe(30000)
    expect(requests[0].params).toBeUndefined()
  })
})
