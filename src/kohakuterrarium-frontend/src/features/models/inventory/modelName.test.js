// @vitest-environment node
import { expect, it } from "vitest"

import { modelName } from "./modelName"

const MODELS = [
  { provider: "server-127-0-0-1", name: "qwen3-8b" },
  { provider: "openai", name: "gpt-6" },
  { provider: "openrouter", name: "gpt-6" },
  { provider: "codex", name: "gpt-6-sol", available: false },
  { login_provider: "openai", name: "gpt-6-sol" },
]

it.each([
  ["server-127-0-0-1/qwen3-8b", "qwen3-8b"],
  ["server-127-0-0-1/qwen3-8b@reasoning=high/x", "qwen3-8b@reasoning=high/x"],
  ["openai/gpt-6", "openai/gpt-6"],
  // The other one of that name has no key.
  ["openai/gpt-6-sol", "gpt-6-sol"],
  ["openrouter/z-ai/glm-5", "z-ai/glm-5"],
  ["old-model", "old-model"],
  [undefined, ""],
])("%s is shown as %s", (selector, shown) => {
  expect(modelName(selector, MODELS)).toBe(shown)
})
