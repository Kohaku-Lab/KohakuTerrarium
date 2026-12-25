import { describe, expect, it } from "vitest"

import { historyRow } from "@/features/history/list/historyRows"

import { recentUnder } from "./recentRow"

describe("recent row", () => {
  it.each([
    [
      "the name the user gave it",
      { title: "Nightly", summary: "Triaging CI", preview: "Why is CI red?" },
      "Nightly",
      "Triaging CI",
    ],
    ["that name alone", { title: "Triaging CI", summary: "Triaging CI" }, "Triaging CI", ""],
    ["its title", { title: "Nightly", preview: "Why is CI red?" }, "Nightly", "Why is CI red?"],
    ["what was said first", { terrarium_name: "swe_team", preview: "Hi" }, "Hi", ""],
    ["its recipe", { terrarium_name: "swe_team", last_user: "" }, "swe_team", ""],
    [
      "the prompt already",
      { title: "Why is CI red", preview: "why is CI  red?" },
      "Why is CI red",
      "",
    ],
    ["its summary", { summary: "Triaging CI", preview: "Why is CI red?" }, "Triaging CI", ""],
    ["a name with only a later prompt", { title: "Old", last_user: "Go on" }, "Old", "Go on"],
  ])(
    "leads with %s, and what it is about or was asked stands below",
    (_, session, headline, asked) => {
      const row = historyRow({ name: "s_3", last_user: "And now?", ...session })
      expect([row.label, recentUnder(row)]).toEqual([headline, asked])
    },
  )
})
