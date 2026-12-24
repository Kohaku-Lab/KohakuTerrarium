import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, expect, it, vi } from "vitest"
import { nextTick } from "vue"

import NodeStoppedBar from "./NodeStoppedBar.vue"
import { useNodeProcessStore } from "@/features/cluster/store/nodeProcess"

const AT = new Date(2026, 0, 5, 14, 20).getTime() / 1000
const STOPPED = { separate: true, state: "stopped", next_try: AT }
const get = vi.hoisted(() => vi.fn())
const start = vi.hoisted(() => vi.fn())
vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  ownNodeAPI: { get, start },
}))

const room = () => document.documentElement.style.getPropertyValue("--kt-top-bar")
afterEach(() => vi.restoreAllMocks())

it("pushes the page down while the creatures are stopped, says when they come back, and starts them", async () => {
  setActivePinia(createPinia())
  vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(34)
  get.mockResolvedValue(STOPPED)
  start.mockResolvedValue({ separate: true, state: "starting" })
  const bar = mount(NodeStoppedBar)
  useNodeProcessStore().status = STOPPED
  await nextTick()
  expect(room()).toBe("34px")
  expect(bar.text()).toContain("14:20")
  await bar.get("[data-test=node-start]").trigger("click")
  await vi.waitFor(() => expect(bar.text()).toBe(""))
  expect(room()).toBe("")
  bar.unmount()
})
