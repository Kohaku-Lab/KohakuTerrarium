import { readFileSync } from "node:fs"

import { describe, expect, it } from "vitest"

import { readSummary, rowFor, skippedReason, summaryToRead } from "./compaction"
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

  it("tells the reader in their language what KT put behind the summary, and leaves the words", () => {
    const written = readFileSync("../kohakuterrarium/core/compact/words.py", "utf8")
    const heading = /^HEADING = "(.+)"$/m.exec(written)[1]
    const own = `Done.\n\n${heading}\nWord for word, the oldest first.\n- $& please`
    const shown = summaryToRead((key) => key, own)
    expect(shown).toBe("Done.\n\n### chat.row.youWrote\nchat.row.youWroteNote\n- $& please")
    expect(summaryToRead((key) => key, "Done.")).toBe("Done.")
  })

  it("keeps a reason it does not know", () => {
    const t = (key) => translate("en", key)
    expect(skippedReason(t, "too_short")).toBe("nothing to summarize yet")
    expect(skippedReason(t, "of a new kind")).toBe("of a new kind")
    expect(skippedReason(t, undefined)).toBe("")
  })
})
