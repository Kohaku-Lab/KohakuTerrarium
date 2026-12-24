import { describe, expect, it } from "vitest"

import { asksOf, dockAsk, waitersOf } from "@/features/shell/waiting/asks"
import { sessionState, stateLine } from "./inside"
import { createLayers } from "./layers"
import { hiddenMarks, shownJob, stripTabs } from "./strip"

const approval = {
  uiEventType: "confirm",
  payload: {
    tool: "bash",
    args: [{ name: "command", value: "ls" }],
    options: [{ id: "allow_once" }, { id: "deny" }],
  },
}

describe("layers", () => {
  it("opens the same page once, and leaves what lies over it when it is asked for again", () => {
    const over = createLayers()
    over.openTab("status")
    over.openSide("file", { path: "a" })
    over.openTab("status")
    expect(over.layers.value.map((l) => l.kind)).toEqual(["status"])
  })

  it("shows another file in place, without another way back", () => {
    const over = createLayers()
    over.openSide("file", { path: "a" })
    over.openSide("file", { path: "b" })
    expect(over.side.value.payload).toEqual({ path: "b" })
    over.leavePage()
    expect(over.layers.value).toEqual([])
  })

  it("cuts a run of sheets back to a kind it already holds", () => {
    const over = createLayers()
    over.openSheet("inside")
    over.openSheet("model")
    over.openSheet("inside")
    expect(over.depth.value).toBe(1)
  })
})

describe("strip", () => {
  const tabs = [{ waits: true }, { unread: 2 }, {}, { unread: 1 }, { waits: true }]
  const boxes = tabs.map((_, i) => ({ left: i * 100, right: i * 100 + 100 }))

  it("marks the most urgent tab cut off on each side", () => {
    expect(hiddenMarks(tabs, boxes, { left: 100, right: 300 })).toEqual({
      left: "waits",
      right: "waits",
    })
    expect(hiddenMarks(tabs.slice(1), boxes, { left: 100, right: 200 })).toEqual({
      left: "unread",
      right: "waits",
    })
    expect(hiddenMarks(tabs, boxes, { left: 0, right: 500 })).toEqual({ left: "", right: "" })
  })

  it("lets a creature wait, never a channel of the same name", () => {
    const instance = { creatures: [{ name: "a" }], channels: [{ name: "tasks" }] }
    const rows = stripTabs(instance, {}, ["a", "tasks"])
    expect(rows.map((r) => [r.name, r.waits])).toEqual([
      ["a", true],
      ["tasks", false],
    ])
  })

  it("shows the job that holds others up, else the newest", () => {
    const held = { waitingFor: { id: "x" } }
    const jobs = { x: { startedAt: 1 }, y: { startedAt: 5 }, z: { startedAt: 9, ...held } }
    expect(shownJob(jobs).id).toBe("x")
    delete jobs.x
    expect(shownJob(jobs).id).toBe("z")
    expect(shownJob({ x: { name: "x", startedAt: 1 }, y: { name: "y", startedAt: 5 } }).id).toBe(
      "y",
    )
    expect(shownJob({})).toBeNull()
  })
})

describe("inside", () => {
  const row = (busy, status = "running") => ({ kind: "creature", busy, status })

  it("says how many work, or what one creature alone does", () => {
    expect(stateLine([row(true), row(false)])[0][0]).toBe("touch.session.someBusy")
    expect(stateLine([row(false), row(false)])[0][0]).toBe("touch.session.allIdle")
    expect(stateLine([row(false, "stopped")])[0][0]).toBe("touch.session.stopped")
  })

  it("waits for a model's service only while nobody else works", () => {
    const waits = row("outage")
    expect(sessionState([waits, row(false)])).toBe("outage")
    expect(sessionState([waits, row(true)])).toBe("processing")
    expect(stateLine([waits])[0][0]).toBe("outage.state")
  })

  it("is stopped only when every creature is", () => {
    expect(sessionState([row(false, "stopped"), row(false)])).toBe("idle")
    expect(sessionState([row(false, "stopped")])).toBe("stopped")
    expect(sessionState([row(false, "stopped"), row(true)])).toBe("processing")
    expect(sessionState([])).toBe("idle")
  })

  it("is away only when every creature is; else its line counts them apart", () => {
    const away = row(false, "away")
    expect(sessionState([away, away])).toBe("away")
    expect(stateLine([away])[0][0]).toBe("machine.awayShort")
    expect(sessionState([away, row(true)])).toBe("processing")
    expect(stateLine([away, row(true), row(false), row(false), row(false, "stopped")])).toEqual([
      ["lab.count.working", { n: 1 }],
      ["touch.session.countIdle", { n: 2 }],
      ["touch.session.countStopped", { n: 1 }],
      ["machine.countAway", { n: 1 }],
    ])
    expect(sessionState([away, row(false, "stopped")])).toBe("stopped")
  })
})

describe("asks", () => {
  it("takes only this session's questions, and each asker once", () => {
    const items = [
      { key: "1", sessionId: "s", who: "a" },
      { key: "2", sessionId: "t", who: "b" },
      { key: "3", scope: "att", who: "a" },
    ]
    const mine = asksOf(items, "s", "att")
    expect(mine.map((i) => i.key)).toEqual(["1", "3"])
    expect(waitersOf(mine)).toEqual(["a"])
  })

  it("never opens another creature's question or a tight one as a card", () => {
    const other = { key: "o", who: "b", message: approval }
    expect(dockAsk([other], { who: "a" })?.as).toBe("line")
    expect(dockAsk([other], { who: "a", opened: "o", tight: true })?.as).toBe("line")
    expect(dockAsk([other], { who: "a", opened: "o" })?.as).toBe("card")
    expect(dockAsk([], { who: "a" })).toBeNull()
  })

  it("puts the open conversation's own approval first, as a card until it is put away", () => {
    const asks = [
      { key: "o", who: "b", message: approval },
      { key: "m", who: "a", message: approval },
    ]
    expect(dockAsk(asks, { who: "a" })).toEqual({ ask: asks[1], as: "card" })
    expect(dockAsk(asks, { who: "a", closed: ["m"] })).toEqual({ ask: asks[1], as: "line" })
  })

  it("leaves an own plain question to the transcript while that shows it", () => {
    const question = { key: "q", who: "a", message: { uiEventType: "ask_text" } }
    expect(dockAsk([question], { who: "a", onScreen: true })).toBeNull()
    expect(dockAsk([question], { who: "a", onScreen: false })?.as).toBe("line")
    expect(dockAsk([question], { who: "b", onScreen: true })?.as).toBe("line")
  })
})
