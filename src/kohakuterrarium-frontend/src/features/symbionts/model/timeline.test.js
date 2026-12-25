import { describe, expect, it } from "vitest"

import { joinPages, shown } from "@/features/symbionts/model/timeline"
import { translate } from "@/platform/i18n/i18n"

const page = (...seqs) => seqs.map((seq) => ({ seq }))
const seqs = (entries) => entries.map((entry) => entry.seq)

describe("joinPages", () => {
  it("adds only what is new, in order", () => {
    const known = page(1, 2, 3)
    const joined = joinPages(known, page(5, 4, 3, 2))
    expect(seqs(joined.entries)).toEqual([1, 2, 3, 4, 5])
    expect(joined).toMatchObject({ kept: true, changed: true })
  })

  it("starts again from the page when there is a gap", () => {
    const joined = joinPages(page(1, 2), page(9, 8))
    expect(seqs(joined.entries)).toEqual([8, 9])
    expect(joined.kept).toBe(false)
  })
})

describe("shown", () => {
  it("sets the words between the user and it apart from what it did", () => {
    expect(shown({ kind: "user", text: "hi" })).toEqual({ side: "user", text: "hi" })
    expect(shown({ kind: "told", text: "done" })).toEqual({ side: "told", text: "done" })
    expect(
      shown({ kind: "did", do: "asked", session: "g1", creature: "coder", text: "fix it" }),
    ).toMatchObject({
      side: "line",
      label: "did.asked",
      who: "coder",
      session: "g1",
      text: "fix it",
    })
  })

  it.each([
    [{ do: "interrupt" }, "stopped the turn of Ada"],
    [{ do: "stop" }, "stopped this session; it is saved"],
    [{ do: "model", was: "a", now: "b" }, "changed the model of Ada: a → b"],
    [{ do: "model", now: "b" }, "changed the model of Ada to b"],
    [{ do: "times", daily_at: "09:00" }, "has Ada wake by itself every day at 09:00"],
    [{ do: "times", daily_at: "09:00", days: ["mon"] }, "set when Ada wakes by itself"],
    [{ do: "times", remove: true }, "took a time to wake from Ada"],
    [{ do: "move", name: "desk" }, "moved this session to desk"],
    [{ do: "move", name: "" }, "moved this session to this computer"],
    [{ do: "switch", name: "permgate", on: true }, "has Ada ask before it changes something"],
    [{ do: "switch", name: "bash", on: false }, "turned bash off for Ada"],
    [{ do: "channel", name: "ideas", remove: true }, "removed #ideas"],
    [{ do: "wire", name: "Bo", remove: false }, "passes every answer of Ada on to Bo"],
  ])("tells a change in a session in the words of the page: %o", (did, words) => {
    const entry = { kind: "did", creature: "Ada", text: "What the server said.", ...did }
    const view = shown(entry)
    expect(translate("en", `symbionts.${view.label}`, { ...entry, who: view.who })).toBe(words)
    expect(view.text).toBe("")
  })

  it("shows a change it has no words for as the server wrote it down", () => {
    const entry = { kind: "did", do: "model", text: "Ada now uses b." }
    expect(shown(entry)).toMatchObject({ label: "did.changed", text: "Ada now uses b." })
  })

  it("shows the choices of a question", () => {
    expect(
      shown({ kind: "asks", creature: "coder", text: "Which?", choices: ["a", "b"] }).text,
    ).toBe("Which?\na | b")
  })
})
