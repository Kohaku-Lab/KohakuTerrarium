import { expect, it } from "vitest"

import { joined } from "@/features/studio/store/joined"

const made = (config, prompts = {}) => ({ config, prompts })
const read = { name: "read" }
const write = { name: "write" }
const rain = { name: "rain", type: "custom", module: "./tools/rain.py" }

it.each([
  [
    "a tool added here and one written by the keeper",
    made({ tools: [read] }),
    made({ tools: [read, write] }),
    made({ tools: [read, rain] }),
    made({ tools: [read, rain, write] }),
    false,
  ],
  [
    "a tool taken out here while the keeper wrote the prompt",
    made({ tools: [read, write] }, { "prompts/system.md": "old" }),
    made({ tools: [read] }, { "prompts/system.md": "old" }),
    made({ tools: [read, write] }, { "prompts/system.md": "new" }),
    made({ tools: [read] }, { "prompts/system.md": "new" }),
    false,
  ],
  [
    "two settings of one table",
    made({ controller: { llm: "a" } }),
    made({ controller: { llm: "b" } }),
    made({ controller: { llm: "a", temperature: 1 } }),
    made({ controller: { llm: "b", temperature: 1 } }),
    false,
  ],
  [
    "the same prompt, which stays as here and is told",
    made({}, { "prompts/system.md": "old" }),
    made({}, { "prompts/system.md": "mine" }),
    made({}, { "prompts/system.md": "theirs" }),
    made({}, { "prompts/system.md": "mine" }),
    true,
  ],
  [
    "a skill taken out here",
    made({}, { "prompts/skills/a/SKILL.md": "a", "prompts/system.md": "x" }),
    made({}, { "prompts/system.md": "x" }),
    made({}, { "prompts/skills/a/SKILL.md": "a", "prompts/system.md": "y" }),
    made({}, { "prompts/system.md": "y" }),
    false,
  ],
  [
    "an empty list that nobody touched here and the files have no more",
    made({ name: "new", subagents: [] }),
    made({ name: "new", subagents: [] }),
    made({ name: "tea" }),
    made({ name: "tea" }),
    false,
  ],
])("joins %s", (_what, base, mine, fresh, both, clash) => {
  expect(joined(base, mine, fresh)).toEqual({ ...both, clash })
})
