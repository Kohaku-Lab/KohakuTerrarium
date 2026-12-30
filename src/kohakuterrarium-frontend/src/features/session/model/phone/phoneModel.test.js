import { describe, expect, it } from "vitest"

import { contextOfCreature, conversationRows, modelOfCreature } from "./phoneModel"

const INSTANCE = {
  creatures: [
    { name: "worker", llm_name: "codex/a", send_channels: ["tasks"] },
    { name: "lead", is_privileged: true, llm_name: "codex/b", listen_channels: ["tasks"] },
    { name: "idle", running: false, model: "bare" },
  ],
  channels: [{ name: "tasks", description: "Work items" }, { name: "worker" }],
}
const CHAT = {
  _rootSourceName: "lead",
  activeTab: "root",
  modelByTab: { root: { llmName: "codex/live" } },
  processingByTab: { worker: true },
  unreadCounts: { root: 4, worker: 2, "ch:tasks": 1 },
}

describe("phone conversations", () => {
  it("lists the privileged node first, then creatures, then designed channels, with what a row shows", () => {
    expect(conversationRows(INSTANCE, CHAT)).toEqual([
      {
        key: "root",
        kind: "creature",
        creature: INSTANCE.creatures[1],
        name: "lead",
        status: "running",
        privileged: true,
        guest: false,
        busy: false,
        unread: 0,
        active: true,
        detail: "codex/live",
      },
      {
        key: "worker",
        kind: "creature",
        creature: INSTANCE.creatures[0],
        name: "worker",
        status: "running",
        privileged: false,
        guest: false,
        busy: true,
        unread: 2,
        active: false,
        detail: "codex/a",
      },
      {
        key: "idle",
        kind: "creature",
        creature: INSTANCE.creatures[2],
        name: "idle",
        status: "stopped",
        privileged: false,
        guest: false,
        busy: false,
        unread: 0,
        active: false,
        detail: "bare",
      },
      {
        key: "ch:tasks",
        kind: "channel",
        channel: INSTANCE.channels[0],
        name: "tasks",
        status: null,
        privileged: false,
        busy: false,
        unread: 1,
        active: false,
        detail: "Work items",
      },
    ])
    expect(conversationRows(null, {})).toEqual([])
  })

  it("reads a creature's model live from its chat key first", () => {
    expect(modelOfCreature(INSTANCE, CHAT, "lead")).toBe("codex/live")
    expect(modelOfCreature(INSTANCE, CHAT, "worker")).toBe("codex/a")
    expect(modelOfCreature(INSTANCE, { modelByTab: { worker: { model: "m" } } }, "worker")).toBe(
      "m",
    )
    // Told without a name: another model is newer than the record, the same one keeps its options.
    const named = { name: "worker", model: "acme-a", llm_name: "acme/a@reasoning=high" }
    const told = (model) =>
      modelOfCreature({ creatures: [named] }, { modelByTab: { worker: { model } } }, "worker")
    expect(["acme-b", "acme-a", "a"].map(told)).toEqual(["acme-b", named.llm_name, named.llm_name])
    expect(modelOfCreature(INSTANCE, CHAT, "")).toBe("")
    expect(modelOfCreature(INSTANCE, CHAT, "ghost")).toBe("")
  })
})

describe("contextOfCreature", () => {
  it("reads the live length and window first, then the creature snapshot", () => {
    const instance = {
      creatures: [
        { name: "lead", is_privileged: true, max_context: 200000, context_window: 400000 },
        { name: "worker", max_context: 128000, context_limit: 100000, context_length: 0 },
      ],
    }
    const chat = {
      _rootSourceName: "lead",
      modelByTab: { root: { maxContext: 500000, contextWindow: 1000000 } },
    }
    expect(contextOfCreature(instance, chat, "lead")).toEqual({
      maxContext: 500000,
      contextWindow: 1000000,
      limit: 500000,
      length: null,
    })
    expect(contextOfCreature(instance, chat, "worker")).toEqual({
      maxContext: 128000,
      contextWindow: null,
      limit: 100000,
      length: 0,
    })
    const nothing = { maxContext: 0, contextWindow: null, limit: 0, length: null }
    expect(contextOfCreature(instance, chat, "")).toEqual(nothing)
  })
})
