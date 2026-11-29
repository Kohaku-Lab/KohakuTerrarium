import { describe, expect, it } from "vitest"

import { messages } from "./index.js"
import viewProposals from "./viewProposals.js"
import { translate } from "@/utils/i18n"

describe("view-proposal strings", () => {
  it("every locale carries every key", () => {
    const keys = Object.keys(viewProposals.en)
    expect(Object.keys(viewProposals).sort()).toEqual(Object.keys(messages).sort())
    for (const locale of Object.keys(messages)) {
      expect(Object.keys(viewProposals[locale]).sort()).toEqual([...keys].sort())
      for (const key of keys) expect(messages[locale][key]).toBe(viewProposals[locale][key])
    }
  })

  it("the chat line names the view", () => {
    for (const locale of Object.keys(messages))
      expect(translate(locale, "viewProposal.stub", { title: "Trace" })).toContain("Trace")
  })
})
