import { expect, it } from "vitest"

import { optionLine, optionWords, sameChoice } from "@/features/models/named/optionWords"
import { translate } from "@/platform/i18n/i18n"

const t = (key) => translate("en", key)
const ROW = {
  max_context: 1000000,
  reasoning_effort: "",
  extra_body: { mode: "auto" },
  variation_groups: {
    mode: { auto: { "extra_body.mode": "auto" }, plan: { "extra_body.mode": "plan" } },
    thought_level: { xhigh: { "extra_body.thought_level": "xhigh" } },
    reasoning: { off: { reasoning_effort: "" }, high: { reasoning_effort: "high" } },
  },
}

it.each([
  [
    "what the model does anyway is left out",
    { mode: "auto", thought_level: "xhigh" },
    "Thinking xhigh",
  ],
  ["another option of the same group is said", { mode: "plan" }, "Mode plan"],
  ["the length of the context, only another one", { context: "1000000" }, ""],
  ["a context that is cut", { context: "400000" }, "Context 400k"],
  ["a group without a word for it", { answer_style: "terse" }, "answer style terse"],
])("%s", (_, chosen, said) => {
  expect(optionLine(optionWords(chosen, ROW, t))).toBe(said)
})

it("says every option of a model it does not know, and their values alone where it is short", () => {
  const words = optionWords({ mode: "auto", reasoning: "high" }, null, t)
  expect(optionLine(words)).toBe("Mode auto · Reasoning high")
  expect(optionLine(words, true)).toBe("auto · high")
})

it.each([
  ["agy/helium@mode=auto", "agy/helium", true],
  ["agy/helium@reasoning=high,context=400k", "agy/helium@context=400000,reasoning=high", true],
  ["agy/helium@mode=plan", "agy/helium", false],
  ["agy/helium@context=400k", "agy/helium", false],
  ["openai/helium", "agy/helium", false],
  ["", "", false],
])("%s means the same as %s: %s", (one, other, same) => {
  const models = [{ ...ROW, provider: "agy", name: "helium" }]
  expect(sameChoice(one, other, models)).toBe(same)
})
