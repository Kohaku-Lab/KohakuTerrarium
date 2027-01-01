// @vitest-environment node
import { describe, expect, it } from "vitest"

import { quietText } from "@/features/gems/model/diary"
import { dayHeading, streamOf } from "@/features/gems/model/stream"
import { translate } from "@/platform/i18n/i18n"

const t = (key, params) => translate("en", key, params)
const NOW = new Date(2026, 11, 23, 22, 0)
const at = (day, hour) => new Date(2026, 11, day, hour).getTime() / 1000

let seq = 0
const entry = (day, hour, more = {}) => ({
  seq: ++seq,
  started: at(day, hour),
  ended: at(day, hour) + 30,
  why: [{ kind: "look", text: "" }],
  nothing: false,
  error: "",
  ...more,
})
const quiet = (day, hour, more = {}) => entry(day, hour, { nothing: true, ...more })
const row = (role, day, hour, more = {}) => ({ role, at: at(day, hour), ...more })
const words = (day, hour) => row("user", day, hour)
const answer = (day, hour) => row("assistant", day, hour)
const woke = (day, hour, more = {}) =>
  row("trigger", day, hour, { why: [{ kind: "look", text: "" }], ...more })
const letter = (day, hour) => row("trigger", day, hour, { inbound: true })

/** Each item as `[heading, what it is]`. */
function shown(rows, entries, options) {
  const items = streamOf(rows, entries, options)
  return items.map((item, i) => [
    dayHeading(item, items[i - 1], t, "en", NOW),
    item.kind === "quiet" ? quietText(item, t) : item.entry ? item.entry.seq : item.kind,
  ])
}

describe("wakes that found nothing", () => {
  const LINE = "Woke 2 times, nothing to do."

  it("take one line for a day, where the last of them was", () => {
    const work = entry(23, 12)
    expect(shown([], [quiet(23, 9), work, quiet(23, 21)])).toEqual([
      ["today", work.seq],
      ["", `9:00–21:00 ${LINE}`],
    ])
  })

  it("join days with nothing else in them, and no others", () => {
    const work = entry(20, 9)
    const entries = [quiet(19, 9), work, quiet(20, 21), quiet(21, 9), quiet(22, 9), quiet(23, 9)]
    expect(shown([], entries)).toEqual([
      ["Saturday", "Woke, nothing to do."],
      ["Sunday", work.seq],
      ["", "Woke, nothing to do."],
      ["Monday – today", "Woke 3 times, nothing to do."],
    ])
  })

  it("leave words of the user between them where they are", () => {
    const rows = [woke(23, 9), words(23, 12), answer(23, 12), woke(23, 21)]
    expect(shown(rows, [quiet(23, 9), quiet(23, 21)])).toEqual([
      ["today", "talk"],
      ["", `9:00–21:00 ${LINE}`],
    ])
  })

  it("never hold one that failed", () => {
    const failed = quiet(23, 12, { error: "no model" })
    expect(shown([], [quiet(23, 9), failed])).toHaveLength(2)
  })
})

describe("a wake and its entry in the diary", () => {
  it("are joined by when it began, whatever the clock of the row says", () => {
    const [first, second] = [entry(23, 9), entry(23, 10)]
    const rows = [woke(23, 11, { wake: second.started }), woke(23, 12, { wake: first.started })]
    expect(streamOf(rows, [first, second]).map((item) => item.entry)).toEqual([second, first])
  })

  it("are joined by their time where the row does not say it", () => {
    const [first, second] = [entry(23, 9), entry(23, 10)]
    const rows = [woke(23, 9), answer(23, 9), woke(23, 10)]
    const items = streamOf(rows, [first, second])
    expect(items.map((item) => item.entry)).toEqual([first, second])
    expect(items[0].turn.rows).toHaveLength(2)
  })

  it("wait for each other while it runs", () => {
    expect(shown([woke(23, 9), answer(23, 9)], [])).toEqual([["today", "wake"]])
  })

  it("stand by the entry alone where the conversation lacks the turn", () => {
    const cut = entry(23, 9)
    expect(shown([words(23, 8), words(23, 10)], [cut])).toEqual([
      ["today", "talk"],
      ["", cut.seq],
      ["", "talk"],
    ])
  })

  it("leave out entries from before what is loaded of the conversation", () => {
    const old = entry(20, 9)
    const rows = [words(23, 8)]
    expect(shown(rows, [old], { whole: false })).toEqual([["today", "talk"]])
    expect(shown(rows, [old])).toHaveLength(2)
  })

  it("hold the steps of one whose beginning is not loaded", () => {
    const long = entry(23, 9)
    const [item] = streamOf([answer(23, 9), answer(23, 9)], [long], { whole: false })
    expect([item.entry, item.turn.rows.length]).toEqual([long, 2])
  })
})

describe("words in the stream", () => {
  it("of the user during a wake, and the answer to them, are no steps of it", () => {
    const work = entry(23, 9)
    const rows = [
      woke(23, 9, { wake: work.started }),
      answer(23, 9),
      row("user", 23, 9, { midTurn: true }),
      answer(23, 9),
    ]
    const items = streamOf(rows, [work])
    expect(items.map((item) => [item.kind, item.turn.rows.length])).toEqual([
      ["wake", 2],
      ["talk", 2],
    ])
  })

  it("of other creatures are one line, until it tells the user something", () => {
    const said = (day, hour) => row("assistant", day, hour, { says: true })
    const rows = [
      ...[letter(23, 9), answer(23, 9), letter(23, 10), answer(23, 10)],
      ...[letter(23, 11), said(23, 11), letter(23, 12), answer(23, 12), words(23, 13)],
    ]
    const items = streamOf(rows, [])
    expect(items.map((item) => [item.kind, item.turns?.length, item.tells])).toEqual([
      ["aside", 2, false],
      ["aside", 1, true],
      ["aside", 1, false],
      ["talk", undefined, undefined],
    ])
  })

  it("stand for what it did in a conversation", () => {
    const talked = entry(23, 9, { why: [{ kind: "talk", text: "" }] })
    expect(shown([words(23, 9)], [talked])).toEqual([["today", "talk"]])
  })
})
