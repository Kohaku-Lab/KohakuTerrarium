import { describe, expect, it } from "vitest"

import { joinPages, shown } from "@/features/symbionts/model/timeline"

const page = (...seqs) => seqs.map((seq) => ({ seq }))
const seqs = (entries) => entries.map((entry) => entry.seq)

describe("joinPages", () => {
  it("adds only what is new, in order", () => {
    const known = page(1, 2, 3)
    const joined = joinPages(known, page(5, 4, 3, 2))
    expect(seqs(joined.entries)).toEqual([1, 2, 3, 4, 5])
    expect(joined).toMatchObject({ kept: true, changed: true })
  })

  it("keeps the same list when nothing came", () => {
    const known = page(1, 2)
    expect(joinPages(known, page(2, 1))).toEqual({ entries: known, kept: true, changed: false })
    expect(joinPages(known, page(2, 1)).entries).toBe(known)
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

  it("reads the creature out of an address in one piece", () => {
    expect(shown({ kind: "did", do: "wrote", session: "g1/coder", text: "go on" })).toMatchObject({
      session: "g1",
      who: "coder",
    })
  })

  it("shows the choices of a question", () => {
    expect(
      shown({ kind: "asks", creature: "coder", text: "Which?", choices: ["a", "b"] }).text,
    ).toBe("Which?\na | b")
  })

  it("has a line for a change it does not know by name", () => {
    expect(shown({ kind: "did", do: "project_add", place: "p", text: "added p" })).toMatchObject({
      label: "did.changed",
      text: "added p",
    })
  })
})
