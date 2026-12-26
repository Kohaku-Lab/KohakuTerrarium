import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { useChatStore } from "@/features/chat/store/chat"
import { agentRows, contextRows } from "@/features/session/model/status/statusModel"
import { terrariumAPI } from "@/platform/api/api"
import { noCost } from "@/platform/cost/cost"

function tokenEvent(id, prompt, completion) {
  return {
    type: "token_usage",
    event_id: id,
    turn_index: id,
    branch_id: 0,
    prompt_tokens: prompt,
    completion_tokens: completion,
    total_tokens: prompt + completion,
    _history_key: `e:${id}`,
  }
}

function page(events, { older = true } = {}) {
  return {
    events,
    messages: [],
    history_page: {
      version: 1,
      stream: "events",
      history_id: "h1",
      before: "b1",
      after: "a1",
      has_older: older,
      has_newer: false,
      reset_required: false,
    },
    live_job_ids: [],
    is_processing: false,
  }
}

const usage = (prompt, completion, cached = 0) => ({
  prompt,
  completion,
  cached,
  total: prompt + completion,
})

function instance(creatures) {
  return { id: "g", graph_id: "g", type: "terrarium", has_root: false, creatures }
}

let chat
beforeEach(() => {
  setActivePinia(createPinia())
  chat = useChatStore()
  chat._instanceId = "g"
  chat._instanceGraphId = "g"
  chat._instanceType = "terrarium"
  chat._ws = { close() {}, send() {}, readyState: 1 }
  chat.tabs = ["alice"]
  chat.activeTab = "alice"
})
afterEach(() => {
  chat._ws = null
  chat._cleanup()
  vi.restoreAllMocks()
})

describe("per-creature token usage comes from the backend", () => {
  it("shows a never-opened creature's totals and context from the instance snapshot", () => {
    chat.initForInstance(
      instance([
        { name: "alice", token_usage: usage(100, 10), context_tokens: 100 },
        { name: "bob", token_usage: usage(48000, 2000, 900), context_tokens: 30000 },
      ]),
    )
    const inst = instance([
      { name: "alice", max_context: 0 },
      { name: "bob", max_context: 100000 },
    ])
    const rows = agentRows(inst, { tokenUsage: chat.tokenUsage })
    expect(rows.find((r) => r.name === "bob").tokens).toBe(50000)
    const ctx = contextRows(inst, { tokenUsage: chat.tokenUsage })
    expect(ctx.find((r) => r.name === "bob").pct).toBe(30)
    expect(chat.sessionTokenTotals.total).toBe(50110)
  })

  it("replaces totals on live frames instead of adding them", () => {
    const frame = (totals, context) => ({
      activity_type: "token_usage",
      prompt_tokens: context,
      completion_tokens: 5,
      totals,
      context_tokens: context,
    })
    chat._handleActivity("bob", frame(usage(1000, 100), 400))
    chat._handleActivity("bob", frame(usage(1400, 105), 400))
    expect(chat.tokenUsage.bob.total).toBe(1505)
    expect(chat.tokenUsage.bob.lastPrompt).toBe(400)
  })

  it("does not lock in a live delta when the tab is opened later", async () => {
    chat._handleActivity("bob", {
      activity_type: "token_usage",
      prompt_tokens: 10,
      completion_tokens: 2,
      totals: usage(5000, 500),
      context_tokens: 10,
    })
    vi.spyOn(terrariumAPI, "getHistoryPage").mockResolvedValue(
      page([tokenEvent(1, 10, 2), tokenEvent(2, 20, 3)]),
    )
    await chat._loadHistory("bob")
    expect(chat.tokenUsage.bob.total).toBe(5500)
    expect(chat.tokenUsage.bob.partial).toBeUndefined()
  })

  it("does not shrink backend totals to a partial history window", async () => {
    chat._applyCreatureUsage("alice", usage(80000, 8000), 12000)
    vi.spyOn(terrariumAPI, "getHistoryPage").mockResolvedValue(
      page([tokenEvent(1, 300, 30)], { older: true }),
    )
    await chat._loadHistory("alice")
    expect(chat.tokenUsage.alice.total).toBe(88000)
    expect(chat.tokenUsage.alice.lastPrompt).toBe(12000)
  })

  it("zeroes context fill on compaction and clear while keeping totals", () => {
    chat._applyCreatureUsage("bob", usage(90000, 900), 85000)
    chat._handleActivity("bob", { activity_type: "compact_complete", round: 1, context_tokens: 0 })
    expect(chat.tokenUsage.bob.lastPrompt).toBe(0)
    expect(chat.tokenUsage.bob.total).toBe(90900)
    chat._applyCreatureUsage("bob", usage(91000, 950), 2000)
    chat._handleActivity("bob", { activity_type: "context_cleared", context_tokens: 0 })
    expect(chat.tokenUsage.bob.lastPrompt).toBe(0)
  })

  it("ignores a snapshot older than the live frames already applied", () => {
    chat._applyCreatureUsage("bob", usage(500, 50), 300)
    chat._adoptCreatureUsage(
      instance([{ name: "bob", token_usage: usage(400, 40), context_tokens: 9 }]),
    )
    expect(chat.tokenUsage.bob.total).toBe(550)
    chat._adoptCreatureUsage(
      instance([{ name: "bob", token_usage: usage(500, 50), context_tokens: 0 }]),
    )
    expect(chat.tokenUsage.bob.lastPrompt).toBe(0)
  })
})

describe("servers without running totals", () => {
  it("marks a delta-only source partial so its history load rebuilds it", async () => {
    chat._handleActivity("bob", {
      activity_type: "token_usage",
      prompt_tokens: 10,
      completion_tokens: 2,
      total_tokens: 12,
    })
    expect(chat.tokenUsage.bob.partial).toBe(true)
    vi.spyOn(terrariumAPI, "getHistoryPage").mockResolvedValue(
      page([tokenEvent(1, 100, 10), tokenEvent(2, 10, 2)], { older: false }),
    )
    await chat._loadHistory("bob")
    expect(chat.tokenUsage.bob.total).toBe(122)
  })
})

describe("token updates of work that has no block of its own", () => {
  it("count in the session total and leave a running sub-agent's figures alone", () => {
    const update = (job_id, subagent, total_tokens) =>
      chat._handleActivity("alice", {
        type: "activity",
        activity_type: "subagent_token_update",
        job_id,
        subagent,
        total_tokens,
        prompt_tokens: total_tokens,
        completion_tokens: 0,
      })
    const block = {
      type: "tool",
      kind: "subagent",
      name: "explore",
      jobId: "j1",
      status: "running",
    }
    chat.messagesByTab = { alice: [{ id: "a1", role: "assistant", parts: [block] }] }
    const part = chat.messagesByTab.alice[0].parts[0]

    update("j1", "explore", 500)
    update("usage_1", "memory", 42)
    update("usage_2", "memory", 8)

    expect(part.total_tokens).toBe(500)
    expect(chat.sessionTokenTotals.total).toBe(550)
  })
})

describe("the tokens of the sub-agents", () => {
  const used = (source, activity_type, job_id, prompt_tokens, completion_tokens) =>
    chat._handleActivity(source, {
      ...{ activity_type, name: "explore", job_id, prompt_tokens, completion_tokens },
      total_tokens: prompt_tokens + completion_tokens,
    })

  it("count beside those of every creature, by the highest figure of each job", () => {
    chat.messagesByTab = { alice: [], bob: [] }
    chat._applyCreatureUsage("alice", usage(1000, 200, 50), 0)
    chat._applyCreatureUsage("bob", usage(300, 100), 0)
    // A job tells what it has used so far; the last one arrives late.
    for (const prompt of [250, 420, 330]) used("alice", "subagent_token_update", "j1", prompt, 80)
    // Two creatures may give their jobs the same name.
    used("bob", "subagent_done", "j1", 100, 20)
    expect(chat.sessionTokenTotals).toMatchObject(usage(1820, 400, 50))
  })

  it("are not counted twice when the record is read again", () => {
    const events = [
      tokenEvent(1, 250, 90),
      { ...tokenEvent(2, 120, 30), type: "subagent_result", job_id: "j9" },
    ]
    for (let twice = 0; twice < 2; twice++) chat._restoreTokenUsage("alice", events)
    expect(chat.sessionTokenTotals.total).toBe(490)
  })
})

describe("what the tokens cost", () => {
  const cost = (fields) => ({ ...noCost(), ...fields })

  it("takes the totals the backend sends, and adds the sub-agents to those of the session", () => {
    chat._handleActivity("bob", {
      activity_type: "token_usage",
      prompt_tokens: 10,
      cost_usd: 0.1,
      totals: { ...usage(1000, 100), cost_usd: 0.5, covered_usd: 0.5, covered_tokens: 1100 },
    })
    expect(chat.tokenUsage.bob.cost).toEqual(
      cost({ cost_usd: 0.5, covered_usd: 0.5, covered_tokens: 1100 }),
    )
    const child = { activity_type: "subagent_token_update", job_id: "j", prompt_tokens: 40 }
    chat.messagesByTab = { alice: [] }
    chat._handleActivity("alice", { ...child, total_tokens: 40, cost_usd: 0.1 })
    chat._handleActivity("alice", { ...child, total_tokens: 90, cost_usd: 0.25 })
    expect(chat.sessionTokenTotals.cost.cost_usd).toBeCloseTo(0.75)
    expect(chat.sessionTokenTotals.cost.covered_usd).toBe(0.5)
  })

  it("adds up calls of a backend that sends no totals", () => {
    const call = { activity_type: "token_usage", prompt_tokens: 10, total_tokens: 10 }
    chat._handleActivity("bob", { ...call, cost_usd: 0.1 })
    chat._handleActivity("bob", { ...call, cost_usd: 0.2 })
    chat._handleActivity("bob", call)
    expect(chat.tokenUsage.bob.cost.cost_usd).toBeCloseTo(0.3)
    expect(chat.tokenUsage.bob.cost.unpriced_tokens).toBe(10)
  })
})
