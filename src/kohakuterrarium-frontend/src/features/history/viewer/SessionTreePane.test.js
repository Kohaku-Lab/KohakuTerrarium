import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { expect, it, vi } from "vitest"

import { useSessionDetailStore } from "@/features/history/store/sessionDetail"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

import SessionTreePane from "./SessionTreePane.vue"

it("opens the session it came from, and one that came from it, as a tab of their own", async () => {
  setActivePinia(createPinia())
  const detail = useSessionDetailStore()
  detail.name = "here"
  detail.tree = {
    nodes: [
      { id: "before", is_parent_stub: true },
      { id: "here", is_focus: true },
      { id: "after", is_child_stub: true, fork_point: 9, fork_turn: 2 },
    ],
  }
  const open = vi.spyOn(useTabsStore(), "openTab").mockReturnValue()
  const [parent, child] = mount(SessionTreePane).findAll("button")
  expect(child.text()).toContain("at turn 2")
  await parent.trigger("click")
  await child.trigger("click")
  expect(open.mock.calls.map(([tab]) => [tab.kind, tab.id, tab.name])).toEqual([
    ["session-viewer", "session:before", "before"],
    ["session-viewer", "session:after", "after"],
  ])
})
