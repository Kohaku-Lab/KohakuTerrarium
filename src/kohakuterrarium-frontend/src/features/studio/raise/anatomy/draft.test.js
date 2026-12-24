import { describe as suite, expect, it } from "vitest"

import { describe } from "./describe"
import { unsavedParts, withDraft } from "./draft"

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

const t = (key, values) => (values ? `${key} ${JSON.stringify(values)}` : key)
const told = (config, effective = EFFECTIVE) =>
  Object.fromEntries(
    describe({ t, config, prompt: "", effective: withDraft(effective, SAVED, config) }).map(
      (one) => [one.id, JSON.stringify(one)],
    ),
  )
const changedWords = (config) => {
  const before = told(SAVED)
  const after = told(config)
  return Object.keys(before).filter((id) => before[id] !== after[id])
}

suite("the parts of a creature with unsaved changes", () => {
  it.each([
    ["its description", { description: "Reads letters." }, ["who"]],
    ["how hard it thinks", { controller: {} }, ["thinks"]],
    ["a tool more", { tools: [...SAVED.tools, "grep"] }, ["does"]],
    ["its own tool gone", { tools: SAVED.tools.slice(1) }, ["does"]],
    ["the plan of its own time gone", { tools: ["write"] }, ["wakes"]],
    [
      "another time",
      { triggers: [{ ...SAVED.triggers[0], options: { interval: 7200 } }] },
      ["wakes"],
    ],
    ["no memory", { memory: { enabled: false } }, ["remembers"]],
    ["no memory, the short way", { memory: false }, ["remembers"]],
    ["no compaction", { compact: { enabled: false } }, ["remembers"]],
    ["its own plugin gone", { plugins: [] }, ["habits"]],
  ])("tells %s, and the other parts as they were", (_what, change, parts) => {
    const config = { ...SAVED, ...change }
    expect(changedWords(config)).toEqual(parts)
    expect([...unsavedParts({ config: SAVED }, { config })]).toEqual(parts)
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

  it("counts a changed prompt to who it is", () => {
    const before = { config: SAVED, prompts: { "system.md": "a" } }
    expect([...unsavedParts(before, { ...before, prompts: { "system.md": "b" } })]).toEqual(["who"])
  })
})
