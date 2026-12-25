import { mount } from "@vue/test-utils"
import { createPinia } from "pinia"
import { expect, it } from "vitest"

import { whenLabel } from "@/state/sessions/saved/historyRows"
import RailItem from "@/features/shell/rail/running/RailItem.vue"
import {
  projectSessionRows,
  sessionOrderAtDrop,
  sessionSavedName,
} from "@/features/shell/rail/projects/projectSessions"

it("puts live rows first, then unlisted activity before the stored order in each group", () => {
  const session = (name, day) => ({ name, last_active: `2026-05-${day}T00:00:00Z` })
  const saved = [
    session("live-new", "09"),
    session("saved-last", "11"),
    session("live-last", "12"),
    session("saved-first", "01"),
    session("saved-newer", "08"),
    session("live-first", "02"),
    session("saved-new", "06"),
  ]
  const open = (id, savedName, day) => ({
    id,
    saved_name: savedName,
    project: { id: "p" },
    is_live: true,
    last_active: `2026-05-${day}T00:00:00Z`,
  })
  const conversations = [
    open("unpersisted", null, "07"),
    open("new", "live-new", "08"),
    open("first", "live-first", "02"),
    open("last", "live-last", "12"),
    open("pending", "incoming", "15"),
  ]
  const order = ["saved-first", "live-first", "incoming", "saved-last", "live-last", "unpersisted"]
  expect(
    projectSessionRows("p", saved, conversations, saved, order).map(
      (row) => sessionSavedName(row) ?? row.open.id,
    ),
  ).toEqual([
    "live-new",
    "unpersisted",
    "live-first",
    "incoming",
    "live-last",
    "saved-newer",
    "saved-new",
    "saved-first",
    "saved-last",
  ])
})

it("puts pinned ones first by last use, and leaves out what was put away unless it runs or asks", () => {
  const session = (name, day, more) => ({
    name,
    last_active: `2026-05-${day}T00:00:00Z`,
    questions: [],
    ...more,
  })
  const saved = [
    session("a", "01"),
    session("pin-old", "02"),
    session("away", "09"),
    session("asks", "08", { questions: [{ id: "q" }] }),
    session("runs", "03"),
    session("pin-new", "05"),
  ]
  const conversations = [{ id: "r", saved_name: "runs", is_live: true }]
  const hidden = ["away", "asks", "runs"]
  const names = (showHidden) =>
    projectSessionRows(
      "p",
      saved,
      conversations,
      saved,
      saved.map((s) => s.name),
      undefined,
      {
        isPinned: (name) => name.startsWith("pin"),
        isHidden: (name) => hidden.includes(name),
        showHidden,
      },
    ).map(sessionSavedName)
  expect(names(false)).toEqual(["pin-new", "pin-old", "runs", "a", "asks"])
  expect(names(true)).toEqual(["pin-new", "pin-old", "runs", "a", "away", "asks"])
})

it("keeps the place a pinned session has in the stored order when another one is dropped", () => {
  const row = (name, pinned = false) => ({ key: name, session: { name }, pinned, live: false })
  const rows = [row("p", true), row("a"), row("b"), row("c")]
  const order = ["a", "p", "b", "c"]
  expect(sessionOrderAtDrop(rows, order, rows[3], rows[1], "before")).toEqual(["c", "a", "p", "b"])
})

it("matches the indexed project across a project mismatch and distinguishes unknown from idle", async () => {
  const saved = [{ name: "saved", conversation_id: "conversation", title: "Indexed" }]
  const open = {
    id: "conversation",
    conversation_id: "conversation",
    saved_name: "previous-name",
    project: { id: "other" },
    is_live: true,
    runtime_id: "runtime",
    config_name: "Live",
    turn: null,
  }
  const [row] = projectSessionRows("indexed", saved, [open])
  expect(row.open).toBe(open)
  const byName = { ...open, saved_name: "saved", conversation_id: null }
  expect(projectSessionRows("indexed", saved, [byName])[0].open).toBe(byName)
  expect(projectSessionRows("other", [], [open, byName], saved)).toEqual([])
  // A team is listed as its first part, and may run as another one.
  const team = [{ name: "first", parts: [{ name: "first" }, { name: "saved" }] }]
  expect(projectSessionRows("other", team, [byName]).map((one) => one.open)).toEqual([byName])
  expect(projectSessionRows("other", [], [byName], team)).toEqual([])
  const kept = { ...saved[0], kept_by: { kind: "gem", id: "ruby" } }
  expect(projectSessionRows("indexed", [kept], [])).toEqual([])

  const wrapper = mount(RailItem, {
    props: { instance: row.open },
    global: { plugins: [createPinia()] },
  })
  try {
    expect(wrapper.find('[data-test="rail-turn"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="rail-turn-elapsed"]').exists()).toBe(false)
    await wrapper.setProps({ instance: { ...open, turn: { state: "idle" } } })
    expect(wrapper.get('[data-test="rail-turn"]').text()).toBe("Idle")
    expect(wrapper.find('[data-test="rail-turn-elapsed"]').exists()).toBe(false)
  } finally {
    wrapper.unmount()
  }
})

it("says of a session at rest how its turn ended and when, not how long it took", () => {
  const shown = (state, parts_away = []) => {
    const wrapper = mount(RailItem, {
      props: {
        instance: {
          id: "a",
          is_live: true,
          runtime_id: "a",
          parts_away,
          turn: {
            state,
            started_at: "2025-05-01T00:00:00Z",
            ended_at: "2025-05-01T12:01:05Z",
            now: "2026-05-01T00:02:00Z",
          },
        },
      },
      global: { plugins: [createPinia()] },
    })
    const turn = wrapper.get('[data-test="rail-turn"]')
    const seen = [
      turn.text(),
      turn.classes().find((c) => c.startsWith("text-") && c !== "text-[10px]"),
    ]
    wrapper.unmount()
    return seen
  }
  const when = whenLabel("2025-05-01T12:01:05Z", (key) => key)
  expect(when).not.toBe("")
  expect(shown("stopped")).toEqual([`Stopped${when}`, "text-amber-shadow"])
  expect(shown("failed")).toEqual([`Failed${when}`, "text-coral-shadow"])
  expect(shown("idle")[0]).toBe(when)
  // The part of the team over there may still be at work.
  for (const state of ["idle", "completed"])
    expect(shown(state, ["quarry"])).toEqual([`quarry away${when}`, "text-warm-500"])
  expect(shown("failed", ["quarry"])[0]).toBe(`Failed${when}`)
})

it("keeps a session whose machine is away among the live ones", () => {
  const session = (name, day) => ({ name, last_active: `2026-05-${day}T00:00:00Z` })
  const saved = [session("ended", "12"), session("away", "03"), session("live", "02")]
  const open = [{ id: "l", saved_name: "live", is_live: true }]
  const names = (isAway) =>
    projectSessionRows("p", saved, open, saved, [], isAway).map((row) => sessionSavedName(row))
  expect(names((name) => name === "away")).toEqual(["away", "live", "ended"])
  expect(names()).toEqual(["live", "ended", "away"])
})
