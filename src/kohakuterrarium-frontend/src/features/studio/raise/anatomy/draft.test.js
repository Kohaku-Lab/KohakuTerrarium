import { describe as suite, expect, it } from "vitest"

import { withDraft } from "./draft"

// A creature that has `read` and a timer from its base and `write` and `add_schedule` of its own.
const SAVED = {
  base_config: "@kt-biome/creatures/general",
  description: "Reads the mail.",
  controller: { reasoning_effort: "low" },
  tools: ["write", { name: "add_schedule", type: "trigger" }],
  plugins: ["permgate"],
  triggers: [{ type: "timer", options: { interval: 3600 }, prompt: "Look." }],
}
const EFFECTIVE = {
  model: "m",
  tools: ["read", "write", "add_schedule"],
  wakers: ["add_schedule"],
  own_tools: [],
  subagents: ["explore"],
  plugins: ["budget", "permgate"],
  mcp_servers: [],
  triggers: [
    { type: "timer", name: "", interval: 60, channel: null, prompt: "Base." },
    { type: "timer", name: "", interval: 3600, channel: null, prompt: "Look." },
  ],
  reasoning_effort: "low",
  remembers: true,
  compacts: true,
}

const factsOf = (change) => withDraft(EFFECTIVE, SAVED, { ...SAVED, ...change })

suite("the facts of a creature with unsaved changes", () => {
  it.each([
    [
      "a tool more",
      { tools: [...SAVED.tools, "grep"] },
      "tools",
      ["read", "write", "add_schedule", "grep"],
    ],
    ["its own tool gone", { tools: SAVED.tools.slice(1) }, "tools", ["read", "add_schedule"]],
    ["the plan of its own time gone", { tools: ["write"] }, "wakers", []],
    ["its own plugin gone", { plugins: [] }, "plugins", ["budget"]],
    ["how hard it thinks", { controller: {} }, "reasoning_effort", ""],
    ["no memory, the short way", { memory: false }, "remembers", false],
    ["no compaction", { compact: { enabled: false } }, "compacts", false],
  ])("have %s", (_what, change, fact, value) => {
    expect(factsOf(change)[fact]).toEqual(value)
    const { [fact]: _, ...others } = factsOf(change)
    const { [fact]: __, ...before } = factsOf({})
    if (fact !== "wakers") expect(others).toEqual(before)
  })

  it("have a time once, also where YAML made a number of it", () => {
    const saved = { triggers: [{ type: "schedule", options: { daily_at: 1080 }, prompt: "Look." }] }
    const effective = {
      triggers: [
        {
          type: "schedule",
          name: "",
          daily_at: 1080,
          interval: null,
          channel: null,
          prompt: "Look.",
        },
      ],
    }
    const draft = {
      triggers: [{ type: "schedule", options: { daily_at: "19:00" }, prompt: "Look." }],
    }
    expect(withDraft(effective, saved, draft).triggers.map((one) => one.daily_at)).toEqual([
      "19:00",
    ])
  })

  it("keeps what comes from the base when its own is taken away", () => {
    const facts = withDraft(EFFECTIVE, SAVED, {
      ...SAVED,
      tools: [],
      plugins: [],
      triggers: undefined,
    })
    expect(facts.tools).toEqual(["read"])
    expect(facts.plugins).toEqual(["budget"])
    expect(facts.triggers.map((one) => one.prompt)).toEqual(["Base."])
  })

  it("has only its own config when the base cannot be read", () => {
    const facts = withDraft({ error: "no such package" }, SAVED, {
      ...SAVED,
      memory: { enabled: false },
    })
    expect(facts.tools).toEqual(["write", "add_schedule"])
    expect(facts.wakers).toEqual(["add_schedule"])
    expect(facts.triggers.map((one) => one.interval)).toEqual([3600])
    expect(facts.remembers).toBe(false)
  })
})
