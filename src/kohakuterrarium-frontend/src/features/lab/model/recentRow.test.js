import { describe, expect, it } from "vitest"

import { historyRow } from "@/features/history/list/historyRows"

import { recentHeadline, recentTitle } from "./recentRow"

describe("recent row", () => {
  it("leads with the summary and names the session only by a title the user gave", () => {
    const titled = historyRow({ name: "s_1", title: "Nightly", summary: "Triaging CI" })
    expect([recentHeadline(titled), recentTitle(titled)]).toEqual(["Triaging CI", "Nightly"])
    const untitled = historyRow({ name: "s_2", terrarium_name: "swe_team", summary: "Triaging CI" })
    expect([recentHeadline(untitled), recentTitle(untitled)]).toEqual(["Triaging CI", ""])
  })

  it.each([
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
  ])("leads with %s, and what was asked first stands below", (_, session, headline, asked) => {
    const row = historyRow({ name: "s_3", last_user: "And now?", ...session })
    expect([recentHeadline(row), row.asked]).toEqual([headline, asked])
  })
})
