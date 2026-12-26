// @vitest-environment node
import { describe, expect, it } from "vitest"

import { hudSession, sessionsToFetch } from "./hudModel"

describe("hudSession", () => {
  it("lists each creature with its model and tokens and totals the session", () => {
    const session = hudSession({
      session_id: "s1",
      name: "Build",
      creatures: [
        {
          name: "root",
          running: true,
          llm_name: "gpt",
          token_usage: { total: 1500 },
          context_tokens: 300,
        },
        { creature_id: "c2", model: "m2", token_usage: { total: 500 } },
      ],
    })

    expect(session).toMatchObject({ id: "s1", name: "Build", running: true, tokens: 2000 })
    expect(session.creatures).toEqual([
      { name: "root", running: true, model: "gpt", tokens: 1500, context: 300 },
      { name: "c2", running: false, model: "m2", tokens: 500, context: 0 },
    ])
  })
})

describe("sessionsToFetch", () => {
  it("asks for working sessions first and no more than the limit", () => {
    const listing = [
      { session_id: "a", running: false },
      { session_id: "b", running: true },
      { session_id: "c", running: false },
      { name: "no id" },
    ]

    expect(sessionsToFetch(listing, 2).map((entry) => entry.session_id)).toEqual(["b", "a"])
    expect(sessionsToFetch(null)).toEqual([])
  })
})
