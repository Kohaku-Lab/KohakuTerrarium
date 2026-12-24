import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { expect, it, vi } from "vitest"

import { useSessionDetailStore } from "@/features/history/store/sessionDetail"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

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
