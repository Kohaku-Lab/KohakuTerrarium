import { describe, expect, it } from "vitest"

import { SKIP_REASONS, readSummary, rowFor, skippedReason, writerOf } from "./compaction"
import { writerWords } from "./row/compactWriter.js"
import { translate } from "@/platform/i18n/i18n"

const NOTES = "\n\n[Your memory at this point: your notes.]\n\n## plan\nSTEP\n\n[End of memory]"
const row = (round, status) => ({ role: "compact", round, status })

describe("compaction rows", () => {
  it("takes the notes for the model out of the summary, counting code points", () => {
    const summary = "Goal \u{1f41f} done"
    const event = { summary: summary + NOTES, notes_chars: NOTES.length }
    expect(readSummary(event)).toEqual({ summary, withMemory: true })
    expect(readSummary({ summary })).toEqual({ summary, withMemory: false })
    const wrong = { summary: summary + NOTES, notes_chars: 5 }
    expect(readSummary(wrong)).toEqual({ summary: summary + NOTES, withMemory: false })
  })

  it("gives a new try a row of its own, and an end the row that runs", () => {
    const rows = [row(2, "skipped"), { role: "user" }]
    expect(rowFor(rows, 2, "running")).toBe(null)
    rows.push(row(2, "running"))
    expect(rowFor(rows, 2, "running")).toBe(rows[2])
    expect(rowFor(rows, 2, "done")).toBe(rows[2])
    rows[2].status = "done"
    expect(rowFor(rows, 2, "done")).toBe(rows[2])
    expect(rowFor(rows, 3, "done")).toBe(null)
  })

  it.each(["en", "zh-TW", "zh-CN", "ja", "ko", "de"])("has every reason in %s", (locale) => {
    for (const reason of SKIP_REASONS) {
      const key = `chat.compactSkip.${reason}`
      expect(translate(locale, key)).not.toBe(key)
    }
    expect(translate(locale, "chat.row.memoryKept")).not.toBe("chat.row.memoryKept")
  })

  it("says who wrote the summary and who could not", () => {
    const t = (key, words) => translate("en", key, words)
    const said = (event) => writerWords(t, writerOf(event))
    const failed = { failed_model: { model: "acme/cheap", error: "no key" } }
    expect(said({ llm_name: "acme/org/cheap@reasoning=low" })).toBe("by org/cheap")
    expect(said({ model: "big", ...failed })).toBe("cheap failed (no key); big wrote the summary")
    expect(said(failed)).toBe("cheap failed (no key)")
    expect(said({})).toBe("")
  })

  it("keeps a reason it does not know", () => {
    const t = (key) => translate("en", key)
    expect(skippedReason(t, "too_short")).toBe("nothing to summarize yet")
    expect(skippedReason(t, "of a new kind")).toBe("of a new kind")
    expect(skippedReason(t, undefined)).toBe("")
  })
})
