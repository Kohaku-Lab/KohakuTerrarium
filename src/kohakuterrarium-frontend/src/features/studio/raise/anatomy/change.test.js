import { describe, expect, it } from "vitest"

import { changedParts, takenBack } from "./change"

const BEFORE = {
  config: {
    name: "new-creature",
    description: "Reads the mail.",
    system_prompt_file: "prompts/system.md",
    controller: { reasoning_effort: "low" },
    tools: ["read", { name: "add_schedule", type: "trigger" }],
    triggers: [{ type: "timer", options: { interval: 3600 }, prompt: "Look." }],
    plugins: [
      { name: "permgate" },
      { name: "polite", type: "custom", module: "./plugins/polite.py" },
    ],
  },
  prompts: { "prompts/system.md": "You read mail." },
}
const config = (change) => ({ ...BEFORE, config: { ...BEFORE.config, ...change } })

/** `now` with what `takenBack` says written into it. */
function apply({ config: values, prompts }, now) {
  const next = { config: { ...now.config }, prompts: { ...now.prompts } }
  for (const [key, value] of values) {
    if (value === undefined) delete next.config[key]
    else next.config[key] = value
  }
  for (const [name, text] of prompts) next.prompts[name] = text
  return next
}

describe("what an answer of the keeper changed", () => {
  it.each([
    ["who", { ...BEFORE, prompts: { "prompts/system.md": "You read letters." } }],
    ["who", config({ description: "Reads letters." })],
    ["thinks", config({ controller: { reasoning_effort: "high" } })],
    ["thinks", config({ llm_profile: "other/model" })],
    ["does", config({ tools: [...BEFORE.config.tools, "write"] })],
    ["does", config({ subagents: ["explore"] })],
    ["wakes", config({ tools: ["read"] })],
    ["wakes", config({ triggers: undefined })],
    ["remembers", config({ memory: { enabled: false } })],
    ["habits", config({ plugins: [] })],
  ])("is found in %s, and nothing is left of it once taken back", (id, now) => {
    const changed = changedParts(BEFORE, now)
    expect([...changed.keys()]).toEqual([id])
    expect(changed.get(id).some((text) => text.before !== text.now)).toBe(true)
    const back = apply(takenBack(id, BEFORE, now), now)
    expect([...changedParts(BEFORE, back).keys()]).toEqual([])
  })

  it("is nothing when only the order of the keys is another", () => {
    const [read, waker] = BEFORE.config.tools
    const { name, type } = waker
    const plugins = BEFORE.config.plugins.map((one) =>
      Object.fromEntries(Object.entries(one).reverse()),
    )
    expect(changedParts(BEFORE, config({ tools: [read, { type, name }], plugins })).size).toBe(0)
  })

  it("takes back one part and leaves the others changed, and the new name", () => {
    const now = config({
      name: "post-reader",
      description: "Reads letters.",
      tools: ["read", "write", { name: "add_timer", type: "trigger" }],
    })
    expect([...changedParts(BEFORE, now).keys()].sort()).toEqual(["does", "wakes", "who"])
    const back = apply(takenBack("does", BEFORE, now), now)
    expect([...changedParts(BEFORE, back).keys()].sort()).toEqual(["wakes", "who"])
    expect(apply(takenBack("who", BEFORE, now), now).config.name).toBe("post-reader")
  })

  it("puts the code of a tool with what it can do, and of a plugin with its habits", () => {
    const code = { before: "a = 1", now: "a = 2" }
    const before = {
      ...BEFORE,
      files: {
        "tools/mail.py": code,
        "plugins/polite.py": code,
        "tools/new.py": { before: null, now: "b" },
      },
    }
    const changed = changedParts(before, BEFORE)
    expect(changed.get("does").map((one) => [one.name, one.before, one.now])).toEqual([
      ["tools/mail.py", "a = 1", "a = 2"],
      ["tools/new.py", "", "b"],
    ])
    expect(takenBack("habits", before, BEFORE).files).toEqual(["plugins/polite.py"])
  })
})
