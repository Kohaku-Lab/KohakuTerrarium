// @vitest-environment node
import { describe, expect, it } from "vitest"

import { teamsNow, teamsOf } from "@/features/gems/page/team/teams"

const ended = "2026-12-30T07:00:00Z"
const creature = (name, turn = null, more = {}) => ({ creature_id: name, name, turn, ...more })
const row = (creatures, more = {}) => ({
  ...{ runtime_id: "s1", is_live: true, started_by: "Ruby", creatures },
  ...more,
})
const GEM = { name: "Ruby", session: "home", creature: "Ruby" }
const works = { state: "running" }
const rests = { state: "idle", ended_at: ended }

describe("the teams of a Gems", () => {
  it.each([
    ["works", [creature("Mina", works), creature("Toto", rests)], {}, ["processing", "idle"]],
    // One question outweighs all that go on.
    [
      "waits",
      [creature("Mina", works), creature("Toto", works)],
      { waiting: ["Toto"] },
      ["processing", "waiting"],
    ],
    ["waits", [creature("Mina", rests)], { questions: [{ creature: "Mina" }] }, ["asked"]],
    ["done", [creature("Mina", rests), creature("Toto")], {}, ["idle", "idle"]],
    ["idle", [creature("Mina")], {}, ["idle"]],
    ["done", [creature("Mina", rests, { running: false })], {}, ["stopped"]],
  ])("%s", (state, creatures, more, states) => {
    const [team] = teamsOf([row(creatures, more)], GEM)
    expect(team.state).toBe(state)
    expect(team.members.map((one) => one.state)).toEqual(states)
  })

  it("are the others of its own session and what it began, not what others began", () => {
    const home = row([creature("Ruby", works), creature("Mina")], {
      runtime_id: "home",
      started_by: "",
    })
    const other = row([creature("Lin", works)], { runtime_id: "s2", started_by: "Lapis" })
    const over = row([creature("Lin")], { runtime_id: "s3", is_live: false })
    const teams = teamsOf([home, other, over, row([creature("Toto", works)])], GEM)
    expect(
      teams.map((team) => [team.id, team.own, team.members.map((one) => one.creature.name)]),
    ).toEqual([
      ["home", true, ["Mina"]],
      ["s1", false, ["Toto"]],
    ])
    expect(teamsOf([row([creature("Ruby", works)], { runtime_id: "home" })], GEM)).toEqual([])
  })

  it("stay as done when they ended while the page was open", () => {
    const teams = teamsOf([row([creature("Mina", rests)])], GEM)
    expect(teamsNow(teams, Date.parse(ended) - 1)).toHaveLength(1)
    expect(teamsNow(teams, Date.parse(ended) + 1)).toEqual([])
  })

  it("have the one that waits for the user first", () => {
    const of = (id, turn, more) => row([creature("Mina", turn)], { runtime_id: id, ...more })
    const rows = [of("home", null), of("a", works), of("b", works, { waiting: ["Mina"] })]
    const teams = teamsNow(teamsOf(rows, GEM), 0)
    expect(teams.map((team) => team.id)).toEqual(["b", "a", "home"])
  })
})
