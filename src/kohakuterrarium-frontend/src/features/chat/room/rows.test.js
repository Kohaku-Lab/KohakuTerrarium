import { describe, expect, it, vi } from "vitest"

import {
  clockOf,
  comingsAfter,
  copyableOf,
  dayWords,
  findRow,
  inLanguage,
  isMine,
  momentOf,
  opensRun,
  opensTime,
  quoteOf,
  readableOf,
  reaches,
  saidAt,
  speaksToYou,
  textOf,
} from "./rows"

const at = (time, extra = {}) => ({
  role: "channel",
  sender: "ann",
  senderId: "ann_1",
  timestamp: new Date(time).toISOString(),
  ...extra,
})

describe("what is said to the user", () => {
  const own = { sender: "human", text: "Ready?" }
  it.each([
    ["names them", { content: "@human the draft is ready" }, true],
    ["answers what they wrote", { content: "Yes.", quote: own }, true],
    ["answers a creature", { content: "Yes.", quote: { sender: "bo", sender_id: "bo_1" } }, false],
    [
      "answers a person who joined",
      { content: "Yes.", quote: { ...own, sender_id: "p_1" } },
      false,
    ],
    ["names a creature called human-ish", { content: "@human-ish look" }, false],
    ["names everybody", { content: "@all look" }, false],
  ])("a row that %s", (_, row, expected) => {
    expect(speaksToYou(at("2026-12-27T10:00:00Z", row), ["ann", "human-ish"])).toBe(expected)
  })
  it("is never what they wrote themselves", () => {
    expect(speaksToYou({ sender: "human", content: "I am @human" }, [])).toBe(false)
  })
})

describe("where a turn said something", () => {
  const said = (turnIndex, role, content) => ({
    id: `${turnIndex}${role}`,
    turnIndex,
    role,
    content,
  })
  const rows = [
    said(1, "user", "Which tea?"),
    said(1, "assistant", "| tea | grams |\n| --- | --- |\n| **Oolong** | 40 |"),
    said(2, "user", "Which tea?"),
    {
      id: "2b",
      turnIndex: 2,
      role: "assistant",
      parts: [{ type: "text", content: "`Oolong`, 40" }],
    },
  ]
  it.each([
    [1, "Which tea?", "1user"],
    [2, "Which tea?", "2user"],
    [1, "Oolong 40", "1assistant"],
    [2, "Oolong, 40", "2b"],
    [2, "what a tool said", "2user"],
    [9, "Which tea?", undefined],
  ])("turn %i, %s", (turn, text, id) => {
    expect(saidAt(rows, { turn, text })?.id).toBe(id)
  })

  it("finds what a trigger brought, in the turn it began", () => {
    const woke = (id) => ({ id, role: "trigger", content: "timer", triggerContent: "Tea **now**" })
    const answer = (id, turnIndex) => ({ id, role: "assistant", content: "Poured", turnIndex })
    const wakes = [woke("a"), answer("b", 1), woke("c"), answer("d", 2)]
    expect(saidAt(wakes, { turn: 2, text: "Tea now" }).id).toBe("c")
    const plain = wakes.map(({ turnIndex: _, ...row }) => row)
    expect(saidAt(plain, { turn: 7, text: "Tea now" }).id).toBe("a")
  })
})

describe("how far back the history is read for a place", () => {
  const text = (content, turn_index) => ({ type: "text", content, turn_index })
  const call = { type: "tool_call", name: "grep", args: { q: "tea" } }
  it.each([
    ["the turn itself is not all of it", { turn: 4, text: "tea" }, text("tea", 4), false],
    ["the turn before it", { turn: 4, text: "tea" }, text("cup", 3), true],
    [
      "the words, where turns have no numbers",
      { turn: 4, text: "Green tea" },
      text("**Green** tea"),
      true,
    ],
    ["other words", { turn: 4, text: "Green tea" }, text("Black tea"), false],
    ["the call", { turn: 4, text: "grep: q=tea", tool: "grep" }, call, true],
    [
      "the result",
      { turn: 4, text: "grep: tea.py", tool: "grep" },
      { name: "grep", output: "tea.py: 1" },
      true,
    ],
    [
      "another tool",
      { turn: 4, text: "grep: q=tea", tool: "grep" },
      { ...call, name: "glob" },
      false,
    ],
    ["no words", { turn: null, text: "" }, text("tea"), false],
  ])("%s", (_, said, record, enough) => expect(reaches(said)(record)).toBe(enough))
})

describe("where a turn called a tool", () => {
  const call = (name, args, result = "") => ({
    type: "tool",
    id: `${name}${args.q}`,
    name,
    args,
    result,
  })
  const row = (id, turnIndex, ...parts) => ({ id, turnIndex, role: "assistant", parts })
  const rows = [
    row("a", 1, call("grep", { q: "tea", path: "x" })),
    { id: "ask", turnIndex: 2, role: "user", content: "again" },
    row("b", 2, call("grep", { q: "tea", path: "src" }, "tea.py: 12")),
    row("c", 2, call("grep", { q: "cup", path: "src" })),
  ]
  const found = (from, said, more) => saidAt(from, { tool: "grep", ...said }, more)?.id
  it.each([
    ["its values in another order", 2, "grep: path=src q=cup", "c"],
    ["its result", 2, "grep: tea.py: 12", "b"],
    ["nothing the turn has any more", 2, "grep: q=pot path=lid", "b"],
  ])("by %s", (_, turn, text, id) => expect(found(rows, { turn, text })).toBe(id))

  it("goes by the words alone where the turns have no numbers", () => {
    const old = rows.map(({ turnIndex: _, ...rest }) => rest)
    expect(found(old, { turn: 9, text: "grep: q=cup path=src" })).toBe("c")
    expect(found(old, { turn: 9, text: "grep: q=pot path=src" })).toBeUndefined()
  })

  it("waits for the beginning of the turn while there is more to read", () => {
    const text = "grep: q=pot path=lid"
    expect(found(rows.slice(2), { turn: 2, text }, true)).toBeUndefined()
    expect(found(rows, { turn: 2, text }, true)).toBe("b")
  })
})

describe("who joined and left", () => {
  const T = Date.UTC(2026, 11, 23, 12)
  const rows = [0, 10, 20].map((s) => at(T + s * 1000, { id: `r${s}`, message_id: `m${s}` }))
  const line = (name, joined, s) => ({ creature_id: `${name}_1`, name, joined, ts: T / 1000 + s })
  const shown = (lines, from = rows) => Object.fromEntries(comingsAfter(from, lines))

  it("stands after the message before it, leaving first", () => {
    const lines = [line("ann", true, 5), line("bob", true, 5), line("cy", false, 6)]
    expect(shown(lines)).toEqual({
      m0: [
        { joined: false, names: ["cy"] },
        { joined: true, names: ["ann", "bob"] },
      ],
    })
    expect(shown([line("ann", false, 99)])).toEqual({ m20: [{ joined: false, names: ["ann"] }] })
  })

  it("is not told of the start, nor of what was undone before the next message", () => {
    expect(shown([line("ann", true, -1)])).toEqual({})
    expect(shown([line("ann", false, 11), line("ann", true, 12)])).toEqual({})
    expect(shown([line("ann", false, 11), line("ann", true, 21)])).toEqual({
      m10: [{ joined: false, names: ["ann"] }],
      m20: [{ joined: true, names: ["ann"] }],
    })
    expect(shown([line("ann", true, 5)], [])).toEqual({})
  })

  it("passes a message that has no time yet", () => {
    const waiting = { ...rows[2], id: "w", message_id: "w", timestamp: "" }
    expect(shown([line("ann", false, 30)], [...rows, waiting])).toHaveProperty("m20")
  })
})

describe("rows of a channel", () => {
  it("are the user's only without a sender id, whatever a creature is called", () => {
    expect(isMine({ sender: "human" })).toBe(true)
    expect(isMine({ sender: "human", senderId: "c_1" })).toBe(false)
    expect(isMine({ sender: "ann" })).toBe(false)
  })

  it("show the time at the start, after a pause and on a new day", () => {
    const first = at("2026-12-23T12:00:00")
    expect(opensTime(first, null)).toBe(true)
    expect(opensTime(at("2026-12-23T12:20:00"), first)).toBe(false)
    expect(opensTime(at("2026-12-23T12:26:00"), first)).toBe(true)
    expect(opensTime(at("2026-12-24T00:05:00"), at("2026-12-23T23:55:00"))).toBe(true)
    expect(opensTime({ role: "channel", timestamp: "" }, null)).toBe(false)
  })

  it("name the sender again after another one or a pause, not in between", () => {
    const first = at("2026-12-23T12:00:00")
    expect(opensRun(at("2026-12-23T12:01:00"), first)).toBe(false)
    expect(opensRun(at("2026-12-23T12:01:00", { sender: "bob" }), first)).toBe(true)
    expect(opensRun(at("2026-12-23T12:01:00", { senderId: "ann_2" }), first)).toBe(true)
    expect(opensRun(at("2026-12-23T13:00:00"), first)).toBe(true)
    const by = (model) => at("2026-12-23T12:01:00", { model })
    expect(opensRun(by("openai/a@reasoning=low"), by("openai/a"))).toBe(false)
    expect(opensRun(by("openai/b"), by("openai/a"))).toBe(true)
  })

  it("say the day in words for today and yesterday, else as a date", () => {
    const now = new Date("2026-12-23T18:00:00")
    const say = (time) => momentOf(at(time), "en", now)
    expect(say("2026-12-23T09:05:00")).toMatch(/^Today 09:05/)
    expect(say("2026-12-22T23:59:00")).toMatch(/^Yesterday 11:59/)
    expect(say("2026-12-03T09:05:00")).toMatch(/^Dec 3, 09:05/)
    expect(say("2025-12-23T09:05:00")).toContain("2025")
    expect(momentOf({ timestamp: "" }, "en", now)).toBe("")
  })

  it.each([
    ["the first of today", "2026-12-23T00:05:00", "2026-12-22T23:55:00", "Today"],
    ["later on the same day", "2026-12-23T17:00:00", "2026-12-23T00:05:00", ""],
    ["the first of all", "2026-12-22T09:00:00", "", "Yesterday"],
    ["long ago", "2026-12-03T09:00:00", "2026-12-01T09:00:00", "Thu, Dec 3"],
    ["another year", "2025-12-23T09:00:00", "", "Tue, Dec 23, 2025"],
  ])("name the day over %s", (_, time, before, words) => {
    const now = new Date("2026-12-23T18:00:00")
    expect(dayWords(at(time), before ? at(before) : null, "en", now)).toBe(words)
  })

  it("write the time as the browser's region does, in the language of the page", () => {
    const languages = vi.spyOn(navigator, "languages", "get")
    const now = new Date("2026-12-23T18:00:00")
    const noon = at("2026-12-23T14:05:00")
    languages.mockReturnValue(["zh-TW", "en-GB"])
    expect([clockOf(noon, "en"), momentOf(noon, "en", now)]).toEqual(["14:05", "Today 14:05"])
    languages.mockReturnValue(["en-US"])
    expect(clockOf(noon, "en")).toMatch(/^02:05\sPM$/)
    expect(clockOf(noon, "de")).toBe("14:05")
    languages.mockRestore()
  })

  it("quote on one line without marks, inline UI as a word, and copy without it", () => {
    const text = "**Which** one?\n\n<ui>\n<button>Go</button>\n</ui>\n`a`"
    const row = { sender: "ann", senderId: "ann_1", content: text }
    expect(quoteOf(row)).toEqual({
      sender: "ann",
      sender_id: "ann_1",
      text: "Which one? [inline UI] a",
    })
    expect(textOf(row)).toBe(text)
    expect(readableOf(row)).toBe("**Which** one?\n\n[inline UI]\n`a`")
    expect(copyableOf(row)).toBe("**Which** one?\n\n\n`a`")
    expect(quoteOf({ sender: "a", content: "x".repeat(500) }).text).toHaveLength(160)
  })

  it("give inline UI behind text as a word too, not the one of an example", () => {
    const says = (content) => readableOf({ content })
    expect(says('Which? <ui title="Pick"><button>Go</button></ui> Now.')).toBe(
      "Which? [inline UI] Now.",
    )
    const example = "Write:\n```\n<ui>\n<button>Go</button>\n</ui>\n```\nthen <uint8>"
    expect(says(example)).toBe(example)
    expect(copyableOf({ content: example })).toBe(example)
    const only = "<ui>\n<button>Go</button>\n</ui>"
    expect(says(only)).toBe("[inline UI]")
    expect(copyableOf({ content: only })).toBe(only)
  })

  it("quote what a table, list or link says, and name parts in the user's language", () => {
    const line = (content) => quoteOf({ content }).text
    expect(
      line("## Plan\n\n| Line | Stops |\n|---|:--|\n| North | 6 |\n\nSee [spec](https://e.org)."),
    ).toBe("Plan Line Stops North 6 See spec.")
    // The server's quote is already one line, cut anywhere.
    expect(line("Plan: | Line | Stops | |---|--")).toBe("Plan: Line Stops")
    expect(line("- [x] done\n- [ ] open")).toBe("done open")
    expect(line("a | b in #design, 3 > 2")).toBe("a | b in #design, 3 > 2")
    expect(line("> so be it\n\nyes: a || b || c")).toBe("so be it yes: a || b || c")
    const t = (key) =>
      ({ "room.part.ui": "UI", "room.part.image": "Bild", "room.part.file": "Datei" })[key]
    expect(inLanguage("Go: [inline UI] [image map.png] [file: a.md] [image] [x]", t)).toBe(
      "Go: [UI] [Bild map.png] [Datei a.md] [Bild] [x]",
    )
  })

  it("are found by the id answers name, old ones by the page's", () => {
    const rows = [{ id: "p1" }, { id: "p2", message_id: "m2" }]
    expect(findRow(rows, "m2")).toBe(rows[1])
    expect(findRow(rows, "p1")).toBe(rows[0])
    expect(findRow([{}], "")).toBe(null)
  })
})
