// @vitest-environment node
import { expect, it } from "vitest"

import { withSpoken } from "./withSpoken"

// `|` is the cursor, `[…]` what is marked.
it.each([
  ["|", "你好", "你好|"],
  ["先看|", "這個", "先看這個|"],
  ["run|", "the tests", "run the tests|"],
  ["run |", "the tests", "run the tests|"],
  ["用|跑", "pytest", "用 pytest| 跑"],
  ["(|)", "maybe", "(maybe|)"],
  ["改|。", "store.py", "改 store.py|。"],
  ["把[舊的]拿掉", "這個", "把這個|拿掉"],
])("%j and %j", (draft, said, after) => {
  const marked = /\[(.*)\]/.exec(draft)
  const at = marked ? marked.index : draft.indexOf("|")
  const plain = draft.replace(/[[\]|]/g, "")
  const put = withSpoken(plain, said, [at, at + (marked?.[1].length || 0)])
  expect(`${put.text.slice(0, put.end)}|${put.text.slice(put.end)}`).toBe(after)
})
