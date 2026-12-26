// @vitest-environment node
import { expect, it } from "vitest"

import { byFamily, fold } from "./modelOrder"

it.each([
  [
    "claude-fable-5 claude-fable-5.2 claude-fable-5.1",
    "claude-fable-5.2 claude-fable-5.1 claude-fable-5",
  ],
  [
    "gpt-6-sol gpt-6-luna gpt-6.10-sol gpt-6.2-sol",
    "gpt-6.10-sol gpt-6.2-sol gpt-6-sol gpt-6-luna",
  ],
  [
    "claude-opus-4-7 claude-sonnet-5 claude-opus-4-8",
    "claude-opus-4-8 claude-opus-4-7 claude-sonnet-5",
  ],
  ["qwen3.7-max qwen3-coder qwen3.8-max", "qwen3.8-max qwen3.7-max qwen3-coder"],
  ["deepseek-v4 deepseek-v4.1-1214 deepseek-v4.1", "deepseek-v4.1 deepseek-v4.1-1214 deepseek-v4"],
  [
    "ministral-3-14b glm-5 ministral-3-8b glm-5-1m",
    "ministral-3-14b glm-5 ministral-3-8b glm-5-1m",
  ],
  ["x-ai/grok-4 my-model x-ai/grok-4.5", "x-ai/grok-4.5 x-ai/grok-4 my-model"],
])("%s becomes %s", (listed, wanted) => {
  const names = (text) => text.split(" ").map((name) => ({ name }))
  expect(byFamily(names(listed))).toEqual(names(wanted))
})

it("keeps the families in place when a model of a later one was changed and is listed first", () => {
  const changed = { name: "claude-opus-5.6", source: "user" }
  const others = ["claude-fable-5", "claude-opus-5", "my-own"].map((name) => ({ name }))
  expect(byFamily([changed, ...others]).map((one) => one.name)).toEqual([
    "claude-fable-5",
    "claude-opus-5.6",
    "claude-opus-5",
    "my-own",
  ])
})

it("folds what is not recommended, but not the chosen one, and never everything", () => {
  const names = ({ front, rest }) => [front, rest].map((part) => part.map((one) => one.name))
  const [best, old, chosen] = [
    { name: "best", front: true },
    { name: "old", front: false },
    { name: "chosen", front: false },
  ]
  const other = { name: "of an older KT" }
  expect(names(fold([best, old, chosen, other], (one) => one === chosen))).toEqual([
    ["best", "chosen", "of an older KT"],
    ["old"],
  ])
  expect(names(fold([old, chosen]))).toEqual([["old", "chosen"], []])
})
