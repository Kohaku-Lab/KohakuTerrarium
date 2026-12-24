import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { expect, it, vi } from "vitest"

import DiffTab from "@/features/history/viewer/tabs/DiffTab.vue"
import { useSessionDetailStore } from "@/features/history/store/sessionDetail"
import { sessionAPI } from "@/platform/api/api"

it("compares a fork at once with what it was forked from, told apart by more than the title they share", async () => {
  setActivePinia(createPinia())
  const side = (session_name) => ({ session_name, total_messages: 4 })
  const diff = vi.spyOn(sessionAPI, "getDiff").mockResolvedValue({
    a: side("fork-1"),
    b: side("login_1"),
    shared_prefix_length: 4,
    identical: true,
    a_only: [],
    b_only: [],
  })
  vi.spyOn(sessionAPI, "list").mockResolvedValue({ sessions: [], total: 0 })
  const detail = useSessionDetailStore()
  detail.name = "fork-1"
  detail.tree = {
    nodes: [
      { id: "x1", name: "login_1", title: "Fix the login", is_parent_stub: true },
      { id: "x2", name: "fork-2", title: "Its own fork", is_child_stub: true, fork_turn: 1 },
    ],
  }
  const stub = { template: "<div><slot /></div>" }
  const stubs = { ElSelect: stub, ElOptionGroup: stub, ElOption: true, ElButton: stub }
  const w = mount(DiffTab, { global: { stubs } })
  await flushPromises()
  expect(diff.mock.lastCall.slice(0, 2)).toEqual(["fork-1", "login_1"])
  expect(w.text()).toContain("Parent · Fix the login")
})
