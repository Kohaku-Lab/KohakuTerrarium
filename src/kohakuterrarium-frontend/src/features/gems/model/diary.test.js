import { describe, expect, it } from "vitest"

import { deeds, diaryDays, quietText } from "@/features/gems/model/diary"
import { whyText } from "@/features/gems/model/why"
import { translate } from "@/platform/i18n/i18n"

const t = (key, params) => translate("en", key, params)
const NOW = new Date(2026, 11, 23, 22, 0)
const at = (day, hour, minute = 0) => new Date(2026, 11, day, hour, minute).getTime() / 1000
let seq = 100
const wake = (day, hour, more = {}) => ({
  seq: seq--,
  started: at(day, hour),
  nothing: true,
  error: "",
  ...more,
})
const found = (day, hour) => wake(day, hour, { nothing: false })
const shown = (entries) =>
  diaryDays(entries, t, "en", NOW).map(({ label, rows }) => [
    label,
    rows.map((row) => (row.quiet ? quietText(row, t) : row.entry.seq)),
  ])

describe("quiet wakes in the diary", () => {
  it("are one line in a row, from the first to the last", () => {
    const work = found(23, 12)
    expect(shown([wake(23, 21), wake(23, 15), work, wake(23, 9)])).toEqual([
      [
        "today",
        [
          "15:00–21:00 Looked around 2 times, nothing worth doing.",
          work.seq,
          "Looked around, nothing worth doing.",
        ],
      ],
    ])
  })

  it("join days with nothing else in them", () => {
    const work = found(20, 9)
    const rows = shown([wake(23, 9), wake(22, 21), wake(22, 9), wake(21, 9), work, wake(19, 9)])
    expect(rows).toEqual([
      ["Monday – today", ["Looked around 4 times, nothing worth doing."]],
      ["Sunday", [work.seq]],
      ["Saturday", ["Looked around, nothing worth doing."]],
    ])
  })

  it("keep a day with a deed apart from the quiet days beside it", () => {
    const work = found(22, 12)
    const rows = shown([wake(23, 9), wake(22, 21), work, wake(21, 9)])
    expect(rows.map(([label]) => label)).toEqual(["today", "yesterday", "Monday"])
  })

  it("of a day that is over stand together after what it did", () => {
    const work = found(22, 12)
    expect(shown([wake(22, 21), work, wake(22, 9)])).toEqual([
      ["yesterday", [work.seq, "9:00–21:00 Looked around 2 times, nothing worth doing."]],
    ])
  })

  it("never hold a wake that failed", () => {
    const failed = wake(23, 12, { error: "no model" })
    expect(shown([wake(23, 21), failed, wake(23, 9)])[0][1]).toHaveLength(3)
  })
})

it("names each session of a wake once, and keeps what it told apart", () => {
  const did = [
    { do: "started", session: "a", title: "Tests" },
    { do: "continued", session: "a" },
    { do: "told", text: "Green", result: "r1" },
    { do: "noted", text: "x" },
  ]
  const { told, sessions, others } = deeds({ did })
  expect(told.map((one) => one.result)).toEqual(["r1"])
  expect(sessions.map((one) => one.title)).toEqual(["Tests"])
  expect(others.map((one) => one.do)).toEqual(["noted"])
})

it("says why it woke, with its own words where there are some", () => {
  expect(whyText({ kind: "chosen", text: "" }, t)).toBe("A time it chose")
  expect(whyText({ kind: "chosen", text: "look at CI" }, t)).toBe("A time it chose: look at CI")
  expect(whyText({ kind: "other", text: "a bell" }, t)).toBe("a bell")
})
