import { describe, expect, it } from "vitest"

import { V2_STRINGS } from "@/platform/i18n/sessionTexts"

import { agentRows, contextRows, jobOwnerTab, jobRows, STATE_TONE } from "./statusModel"
import { formatTokens, formatUptime } from "@/platform/cost/usage"

describe("what a creature does", () => {
  const outage = { service: "relay", who: "" }

  it.each([
    ["nothing", {}, "idle"],
    ["a turn", { processing: { c: true } }, "processing"],
    ["a silent service", { processing: { c: true }, outages: { c: outage } }, "outage"],
    [
      "a silent service of its sub-agent",
      { processing: { c: true }, outages: { c: { ...outage, who: "explore" } } },
      "processing",
    ],
  ])("is told with %s, in words and a colour", (_, live, state) => {
    const [row] = agentRows({ creatures: [{ name: "c", running: true }] }, live)
    expect(row.state).toBe(state)
    expect(STATE_TONE[state]).toBeTruthy()
    // The texts of the app say this one, as elsewhere.
    if (state === "outage") return
    for (const words of Object.values(V2_STRINGS))
      expect(words[`status.state.${state}`]).toBeTruthy()
  })
})

describe("status figures", () => {
  it("formats tokens and uptime", () => {
    expect(formatTokens(950)).toBe("950")
    expect(formatTokens(12_345)).toBe("12.3K")
    expect(formatTokens(2_500_000)).toBe("2.5M")
    expect(formatTokens(400_000)).toBe("400K")
    expect(formatTokens(1_000_000)).toBe("1M")
    expect(formatTokens(999_960)).toBe("1M")
    expect(formatTokens(0)).toBe("0")
    const now = Date.parse("2026-10-08T12:00:00Z")
    expect(formatUptime("2026-10-08T11:59:18Z", now)).toBe("42s")
    expect(formatUptime("2026-10-08T08:55:00Z", now)).toBe("3h 05m")
    expect(formatUptime("2026-10-06T08:00:00Z", now)).toBe("2d 4h")
    expect(formatUptime(null, now)).toBe("—")
  })
})

it("lists calls that began in the same moment newest first, as all others", () => {
  const jobs = { a: { startedAt: 1 }, b: { startedAt: 2 }, c: { startedAt: 2 } }
  expect(jobRows(jobs).map((row) => row.id)).toEqual(["c", "b", "a"])
})

describe("status rows", () => {
  const instance = {
    creatures: [
      {
        name: "lead",
        running: true,
        is_privileged: true,
        send_channels: ["tasks"],
        listen_channels: ["report"],
      },
      {
        name: "worker",
        running: false,
        llm_name: "a/b",
        send_channels: ["report"],
        listen_channels: ["tasks"],
      },
    ],
    channels: [{ name: "tasks", type: "broadcast" }, { name: "report" }, { name: "worker" }],
  }

  it("reads the privileged node's usage, job and model from the store's root tab", () => {
    const rows = agentRows(instance, {
      tokenUsage: { root: { prompt: 10, completion: 5 }, lead: { prompt: 999 } },
      runningJobs: {
        j1: { name: "bash", tab: "root", startedAt: 1 },
        j2: { name: "grep", tab: "root", startedAt: 5 },
        j3: { name: "x", tab: "elsewhere", startedAt: 9 },
      },
      modelByTab: { root: { llmName: "codex/gpt" } },
      rootName: "lead",
    })
    expect(
      rows.map((r) => [r.name, r.key, r.status, r.model, r.tokens, r.job?.id || null]),
    ).toEqual([
      ["lead", "root", "running", "codex/gpt", 15, "j2"],
      ["worker", "worker", "stopped", "a/b", 0, null],
    ])
    expect(rows[0].privileged).toBe(true)
  })

  it("measures each creature's context against its own window, privileged first", () => {
    const rows = contextRows(
      {
        max_context: 100_000,
        creatures: [
          { name: "worker", max_context: 32_000 },
          { name: "lead", is_privileged: true },
          { name: "idle" },
        ],
      },
      {
        tokenUsage: { worker: { lastPrompt: 16_000 }, root: { lastPrompt: 90_000 } },
        modelByTab: { root: { maxContext: 200_000, compactThreshold: 100_000 } },
        fallback: { maxContext: 100_000 },
        rootName: "lead",
      },
    )
    expect(rows.map((r) => [r.name, r.maxContext, r.pct, r.compactPct, r.tone])).toEqual([
      ["lead", 200_000, 45, 50, "bad"],
      ["worker", 32_000, 50, 0, "ok"],
      ["idle", 100_000, 0, 0, "ok"],
    ])
  })

  it("measures a conversation that is kept short against that length", () => {
    const [row] = contextRows(
      { creatures: [{ name: "gem", max_context: 1_000_000, context_limit: 100_000 }] },
      {
        tokenUsage: { gem: { lastPrompt: 40_000 } },
        modelByTab: { gem: { compactThreshold: 50_000, contextLimit: 50_000 } },
      },
    )
    expect(row).toMatchObject({ limit: 50_000, maxContext: 1_000_000, pct: 80, tone: "bad" })
  })

  it("finds a job's owning tab, falling back to the first creature conversation", () => {
    expect(jobOwnerTab({ tab: "worker" }, ["root"], [])).toBe("worker")
    expect(jobOwnerTab({}, ["ch:tasks", "solo"], [{ name: "x" }])).toBe("solo")
    expect(jobOwnerTab({}, [], [{ name: "x" }])).toBe("x")
  })
})
