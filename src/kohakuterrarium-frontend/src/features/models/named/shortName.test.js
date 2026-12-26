// @vitest-environment node
import { expect, it } from "vitest"

import { shortName } from "./shortName"

const SONNET = "claude-sonnet-5.6"
const LONG = "openrouter-claude-sonnet-5.6-thinking-preview"

it.each([
  [SONNET, 17, SONNET],
  [SONNET, 16, "…sonnet-5.6"],
  [SONNET, 11, "…sonnet-5.6"],
  // What every model of a maker begins with goes first, then letters of the family; the version stays.
  [SONNET, 10, "sonnet-5.6"],
  [SONNET, 9, "sonne…5.6"],
  [SONNET, 7, "son…5.6"],
  [SONNET, 5, "…5.6"],
  [SONNET, 3, "5.6"],
  [SONNET, 2, "c…"],
  ["gpt-5.6-terra", 9, "5.6-terra"],
  ["gpt-5.6-terra", 8, "5.6-ter…"],
  ["gemini-3.8-flash", 8, "3.8-fla…"],
  ["qwen3.8-max", 8, "…3.8-max"],
  ["kimi-k3.1-pro", 8, "k3.1-pro"],
  ["MiniMax-M4", 8, "MiniM…M4"],
  ["mistral-medium-3.5", 8, "medi…3.5"],
  ["deepseek-flash", 9, "…flash"],
  ["grok-4.7-subscription", 14, "grok-4.7-subs…"],
  ["gpt-5.6-codex-max", 14, "…5.6-codex-max"],
  ["gpt-5.6-codex-max", 12, "…5.6-codex…"],
  ["or-claude-sonnet-5.6", 15, "or…sonnet-5.6"],
  [LONG, 26, "…sonnet-5.6-thinking…"],
  [LONG, 15, "…sonnet-5.6…"],
  [LONG, 8, "son…5.6…"],
  ["qwen3-coder-480b-a35b-instruct", 22, "qwen3-coder-480b-a35b…"],
  // The date behind a name says less than the name.
  ["claude-sonnet-4-5-20250929", 20, "claude-sonnet-4-5…"],
  ["deepseekreasoner", 9, "deepseek…"],
  ["o3", 2, "o3"],
])("%s in %i letters", (name, room, shown) => {
  expect(shortName(name, room)).toBe(shown)
  expect(shown.length).toBeLessThanOrEqual(room)
})
