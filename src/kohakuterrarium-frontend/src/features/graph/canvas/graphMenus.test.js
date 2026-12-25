import { describe, expect, it } from "vitest"

import { menuItemsFor } from "./graphMenus"

const t = (key) => key
const ids = (items) => items.filter((i) => !i.divider).map((i) => i.id)
const view = (extra = {}) => ({ isSample: false, model: { sessions: [{ id: "g" }] }, ...extra })

describe("graph context menus", () => {
  it.each([
    [{}, ["stop"]],
    [{ held: "pause" }, ["stop"]],
    [{ held: "stop" }, ["start"]],
    [{ held: "kill" }, ["start"]],
    [{ held: "stop_session" }, ["start"]],
    [{ held: "end_session" }, ["start"]],
    [{ running: false }, []],
  ])("of one whose machine is away with %o it offers %o, and to remove it", (now, offered) => {
    const item = { status: "away", ...now }
    const shown = ids(menuItemsFor({ kind: "creature", item }, view(), t))
    expect(shown.filter((id) => ["start", "stop"].includes(id))).toEqual(offered)
    expect(shown).toContain("remove")
  })

  it.each([
    ["of KT", { history_edit: true, become_two: true }, true],
    ["of an older machine", null, true],
    ["that another program runs", { history_edit: false, become_two: false }, false],
  ])("a creature %s: becomes two is offered %s, %s", (_, capabilities, offered) => {
    const item = { status: "idle", running: true, capabilities }
    const shown = ids(menuItemsFor({ kind: "creature", item }, view(), t))
    expect(shown.includes("bud")).toBe(offered)
  })

  it.each([
    ["the one session it shows", { id: "g" }, false, true],
    ["several sessions", null, false, false],
    ["sample data", { id: "g" }, true, false],
  ])(
    "of the empty canvas with %s offers to stop it only when there is one",
    (_, item, isSample, can) => {
      const shown = ids(menuItemsFor({ kind: "pane", item }, view({ isSample }), t))
      expect(shown.includes("stop-session")).toBe(can)
    },
  )
})
