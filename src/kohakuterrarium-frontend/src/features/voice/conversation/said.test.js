// @vitest-environment node
import { expect, it } from "vitest"

import { isEcho, joinPieces } from "@/features/voice/conversation/said"

it.each([
  [["幫我看一下。", "這個 bug。"], "幫我看一下，這個 bug。"],
  [["真的嗎？", "我不信。"], "真的嗎？我不信。"],
  [["Fix the till.", "Then run it."], "Fix the till. Then run it."],
  [["打開", "Karyo 的設定。"], "打開 Karyo 的設定。"],
])("pieces %j are one text", (pieces, text) => expect(joinPieces(pieces)).toBe(text))

const READ = "我把收銀機的問題修好了，測試都過了。要不要我推上去？"
it.each([
  ["收銀機的問題修好了 測試都過", false, true],
  ["等一下，先不要推上去", false, false],
  // One word can be the answer, unless the device was heard before.
  ["要", false, false],
  ["要", true, true],
])("whether %s came back from the speaker", (heard, strict, echo) =>
  expect(isEcho(heard, READ, { strict })).toBe(echo),
)
