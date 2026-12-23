import { expect, it } from "vitest"

import { branchOf, canSend, draftOf, emptyDraft, freeName } from "@/features/gems/model/draft"

it("proposes a gem no other Gem is called after", () => {
  expect(freeName()).toBe("Opal")
  expect(freeName(["opal", "Jade"])).toBe("Topaz")
  const all = []
  for (let i = 0; i < 9; i += 1) all.push(freeName(all))
  expect(new Set(all).size).toBe(9)
  expect(all.at(-1)).toBe("Opal 2")
})

it("names the branch as the prompt of the Gem does", () => {
  expect(branchOf(" Red  Ruby ")).toBe("gem/red-ruby")
  expect(branchOf("  ")).toBe("")
})

it("sends only what the setup edits, as copies", () => {
  const gem = {
    id: "ruby",
    name: "Ruby",
    creature: "",
    model: "",
    purpose: "p",
    looks_after: ["/a"],
    settings: { ...emptyDraft((k) => k).settings, slots: ["09:00"], app_notices: false, other: 1 },
  }
  const draft = draftOf(gem)
  expect(draft.settings.app_notices).toBe(false)
  expect("other" in draft.settings || "id" in draft).toBe(false)
  draft.settings.slots.push("10:00")
  draft.looks_after.push("/b")
  expect([gem.settings.slots, gem.looks_after]).toEqual([["09:00"], ["/a"]])
})

it("starts with a name only", () => {
  const draft = emptyDraft((k) => k)
  expect(canSend(draft)).toBe(true)
  expect(canSend({ ...draft, name: " " })).toBe(false)
})
