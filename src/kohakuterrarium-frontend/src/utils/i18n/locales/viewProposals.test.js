import { describe, expect, it } from "vitest"

import { messages } from "./index.js"
import viewProposals from "./viewProposals.js"

describe("view-proposal strings", () => {
  it("every locale carries every key", () => {
    const keys = Object.keys(viewProposals.en)
    expect(Object.keys(viewProposals).sort()).toEqual(Object.keys(messages).sort())
    for (const locale of Object.keys(messages)) {
      expect(Object.keys(viewProposals[locale]).sort()).toEqual([...keys].sort())
      for (const key of keys) expect(messages[locale][key]).toBe(viewProposals[locale][key])
    }
  })

  it("the rollback line names the outcome, not a cause it may not have had", () => {
    expect(viewProposals.en["viewProposal.rolledBack"]).toBe(
      "The change could not be confirmed, so it was undone.",
    )
    for (const locale of Object.keys(viewProposals))
      expect(viewProposals[locale]["viewProposal.rolledBack"]).not.toBe(
        {
          en: "The proposal was no longer active, so the change was undone.",
          "zh-TW": "提議已不再有效，變更已復原。",
          "zh-CN": "提议已不再有效，更改已撤销。",
          ja: "提案はもう有効ではないため、変更を元に戻しました。",
          de: "Der Vorschlag war nicht mehr aktiv, die Änderung wurde zurückgenommen.",
          ko: "제안이 더 이상 유효하지 않아 변경을 되돌렸습니다.",
        }[locale],
      )
  })
})
