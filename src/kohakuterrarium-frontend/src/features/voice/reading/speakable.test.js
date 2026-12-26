import { describe, expect, it } from "vitest"

import "@/platform/i18n/locales"
import { translate } from "@/platform/i18n/i18n"
import { loadLocale, loadAllTexts } from "@/platform/i18n/locales"
import { languageOf, speakable } from "./speakable"

await loadLocale("zh-TW")
await loadAllTexts()
const said = (text, locale = "zh-TW") =>
  speakable(text, (key, values) => translate(locale, key, values)).join("|")

describe("what is read of an answer", () => {
  it.each([
    [
      "## 做好了\n\n**三個**檔案都過了。要 `git push` 嗎？",
      "做好了|三個檔案都過了。|要 git push 嗎？",
    ],
    ["看 `src/kt/session/store.py:142`。", "看 store.py 第 142 行。"],
    ["在 C:\\code\\kt\\main.py 和 ./docs/voice.md", "在 main.py 和 voice.md"],
    ["在 store.py:10-20", "在 store.py 第 10 到 20 行"],
    ["Linux/macOS 都行，3/4 也是，and/or", "Linux/macOS 都行，3/4 也是，and/or"],
    [
      "見[說明](https://a.example/x?y=1)，或 https://www.b.example/long/path。",
      "見說明，或 b.example。",
    ],
    ["版本是 3.0.1，跑了 1.5 秒", "版本是 3.0.1，跑了 1.5 秒"],
    ["```python\na = 1\n\nb = 2\n```\n好了 🎉", "有一段 2 行的 Python，在畫面上。|好了"],
    ["```\nx\n```", "有一段 1 行的內容，在畫面上。"],
    [
      "| 檔案 | 狀態 |\n|---|---|\n| a | 好 |\n| b | 壞 |\n\n完。",
      "有一張 2 列的表格，欄位是檔案、狀態。|完。",
    ],
    ["$$\nx^2\n$$", "有一個算式，在畫面上。"],
    ["![一隻龍](a.png)", "一張圖：一隻龍。"],
    ["- 第一\n- [ ] 第二", "第一|第二"],
    ["叫 test_the_store 就好", "叫 test the store 就好"],
    ["---\n\n***", ""],
  ])("%j", (text, spoken) => {
    expect(said(text)).toBe(spoken)
  })

  it("cuts a long sentence so that no browser stops inside it", () => {
    const pieces = said(`${"這是很長的一句話，".repeat(60)}完`).split("|")
    expect(Math.max(...pieces.map((one) => one.length))).toBeLessThanOrEqual(180)
    expect(pieces.join("")).toBe(`${"這是很長的一句話，".repeat(60)}完`)
  })
})

it.each([
  ["這個 bug 修好了", "zh-TW", "zh-TW"],
  ["這個 bug 修好了", "en", "zh-TW"],
  ["The bug is gone", "zh-TW", "en"],
  ["The bug is gone", "de", "de"],
  ["バグを直しました", "zh-TW", "ja"],
  ["버그를 고쳤습니다", "en", "ko"],
])("reads %j on a page in %s with a voice for %s", (text, locale, language) => {
  expect(languageOf(text, locale)).toBe(language)
})
