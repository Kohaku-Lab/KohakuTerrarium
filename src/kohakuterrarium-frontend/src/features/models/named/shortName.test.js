// @vitest-environment node
import { expect, it } from "vitest"

import { shortName } from "./shortName"

const SONNET = "claude-sonnet-5.6"
const LONG = "openrouter-claude-sonnet-5.6-thinking-preview"

it.each([
  [SONNET, 17, SONNET],
  [SONNET, 16, "…sonnet-5.6"],
  [SONNET, 11, "…sonnet-5.6"],
  [SONNET, 10, "claude…5.6"],
  [SONNET, 7, "claude…"],
  [SONNET, 5, "…5.6"],
  [SONNET, 3, "cl…"],
  ["or-claude-sonnet-5.6", 15, "or…sonnet-5.6"],
  ["gpt-5.6-codex-max", 15, "gpt-5.6-codex…"],
  ["gpt-5.6-codex-max", 12, "gpt-5.6…max"],
  [LONG, 26, "…sonnet-5.6-thinking…"],
  [LONG, 15, "…sonnet-5.6…"],
  ["qwen3-coder-480b-a35b-instruct", 22, "qwen3-coder-480b-a35b…"],
  // The date behind a name says less than the name.
  ["claude-sonnet-4-5-20250929", 20, "claude-sonnet-4-5…"],
  ["deepseekreasoner", 9, "deepseek…"],
  ["o3", 2, "o3"],
])("%s in %i letters", (name, room, shown) => {
  expect(shortName(name, room)).toBe(shown)
  expect(shown.length).toBeLessThanOrEqual(room)
})
