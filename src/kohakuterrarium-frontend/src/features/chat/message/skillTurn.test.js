// @vitest-environment node
import { describe, expect, it } from "vitest"

import { readSkillTurn } from "./skillTurn"

describe("readSkillTurn", () => {
  it("reads the typed line and the instructions back", () => {
    const text = 'Please follow the "tidy" skill:\n\nLook at the diff.\n\nThen commit.'
    expect(readSkillTurn(text)).toEqual({
      line: "/tidy",
      instructions: "Look at the diff.\n\nThen commit.",
    })
    expect(readSkillTurn(`${text}\n\nArguments the user provided: now\nplease`)).toEqual({
      line: "/tidy now\nplease",
      instructions: "Look at the diff.\n\nThen commit.",
    })
  })

  it("leaves other text alone", () => {
    for (const text of [
      "Please follow the rules",
      'He said: Please follow the "x" skill:\n\n',
      "",
      null,
    ])
      expect(readSkillTurn(text)).toBeNull()
  })
})
