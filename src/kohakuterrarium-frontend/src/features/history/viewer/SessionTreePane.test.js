import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { expect, it, vi } from "vitest"

import { useSessionDetailStore } from "@/state/sessions/saved/sessionDetail"
import { useTabsStore } from "@/state/tabs/tabs"

import SessionTreePane from "./SessionTreePane.vue"

it("opens the session it came from, one that came from it and one joined with it, each as a tab of their own", async () => {
  setActivePinia(createPinia())
  const detail = useSessionDetailStore()
  detail.name = "here"
  detail.tree = {
    nodes: [
      { id: "before", is_parent_stub: true },
      { id: "here", is_focus: true },
      {
        id: "child-id",
        name: "after",
        title: "Tides",
        is_child_stub: true,
        fork_point: 9,
        fork_turn: 2,
      },
      { id: "joined", is_merged_stub: true, row: { name: "joined", title: "Ferry times" } },
    ],
  }
  const open = vi.spyOn(useTabsStore(), "openTab").mockReturnValue()
  const [parent, child, joined] = mount(SessionTreePane).findAll("button")
  expect(child.text()).toContain("Tides")
  expect(child.text()).toContain("at turn 2")
  await parent.trigger("click")
  await child.trigger("click")
  expect(joined.text()).toContain("Ferry times")
  await joined.trigger("click")
  expect(open.mock.calls.map(([tab]) => [tab.kind, tab.id, tab.name])).toEqual([
    ["session-viewer", "session:before", "before"],
    ["session-viewer", "session:after", "after"],
    ["session-viewer", "session:joined", "joined"],
  ])
})

it("lists what agents of plugins did apart from attached creatures, and opens it as a trace", async () => {
  setActivePinia(createPinia())
  const detail = useSessionDetailStore()
  detail.name = "here"
  const beside = { type: "attached", host: "ann", plugin: "watch", role: "watcher" }
  detail.tree = {
    nodes: [
      { id: "here", is_focus: true },
      { id: "ann:attached:helper:0", type: "attached", role: "helper" },
      { ...beside, id: "second", started_at: 1_790_000_000 },
      { ...beside, id: "first", started_at: 1_780_000_000 },
    ],
  }
  const pane = mount(SessionTreePane)
  const runs = pane.findAll("[data-test=tree-beside]")
  expect(runs.map((run) => run.text().startsWith("watch · watcher · "))).toEqual([true, true])
  expect(detail.labelOf("first")).toBe(runs[0].text())
  await runs[0].trigger("click")
  expect([detail.activeTab, detail.traceOf]).toEqual(["trace", "first"])
})
