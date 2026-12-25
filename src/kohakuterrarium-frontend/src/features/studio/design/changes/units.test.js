import { expect, it } from "vitest"

import { changedUnits, takenBack } from "@/features/studio/design/changes/units"

const rain = { name: "rain", type: "custom", module: "./tools/rain.py" }
const before = {
  config: { name: "fern", tools: [{ name: "read" }], plugins: [], controller: { llm: "a" } },
  prompts: { "prompts/system.md": "Old." },
  files: {
    "tools/rain.py": { before: null, now: "x" },
    "tools/help.py": { before: null, now: "y" },
  },
}
const now = {
  config: {
    name: "moss",
    tools: [{ name: "read" }, rain, { name: "add_timer", type: "trigger" }],
    plugins: [{ name: "browser" }],
    controller: { llm: "a" },
    compact: { enabled: false },
  },
  prompts: { "prompts/system.md": "New.", "prompts/skills/ferns/SKILL.md": "Mist them." },
}

it("tells what the keeper changed as the page shows it, and not the name", () => {
  expect([...changedUnits(before, now).keys()].sort()).toEqual([
    "plugins:browser",
    "rest",
    "skills:ferns",
    "tools:rain",
    "wakes",
    "who",
  ])
})

it("takes one piece back and leaves the others", () => {
  expect(takenBack(["tools:rain"], before, now)).toEqual({
    config: { tools: [{ name: "read" }, { name: "add_timer", type: "trigger" }] },
    prompts: {},
    files: ["tools/rain.py"],
  })
  expect(takenBack(["who"], before, now)).toEqual({
    config: {},
    prompts: { "prompts/system.md": "Old." },
    files: [],
  })
})

it("takes all back in one go: what came goes, also a skill and what the page does not show", () => {
  const all = [...changedUnits(before, now).keys()]
  const { config, prompts, files } = takenBack(all, before, now)
  expect(config).toEqual({ tools: [{ name: "read" }], plugins: undefined, compact: undefined })
  expect(prompts).toEqual({
    "prompts/system.md": "Old.",
    "prompts/skills/ferns/SKILL.md": undefined,
  })
  expect(files.sort()).toEqual(["tools/help.py", "tools/rain.py"])
})
