import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, expect, it, vi } from "vitest"
import { nextTick } from "vue"

import NodeStoppedBar from "./NodeStoppedBar.vue"
import { useNodeProcessStore } from "@/features/cluster/store/nodeProcess"

const STOPPED = { separate: true, state: "stopped" }
const get = vi.hoisted(() => vi.fn())
const start = vi.hoisted(() => vi.fn())
vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  ownNodeAPI: { get, start },
}))

const room = () => document.documentElement.style.getPropertyValue("--kt-top-bar")
afterEach(() => vi.restoreAllMocks())

it("pushes the page down while the creatures wait to be started, and starts them", async () => {
  setActivePinia(createPinia())
  vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(34)
  get.mockResolvedValue(STOPPED)
  start.mockResolvedValue({ separate: true, state: "starting" })
  const bar = mount(NodeStoppedBar)
  useNodeProcessStore().status = STOPPED
  await nextTick()
  expect(room()).toBe("34px")
  await bar.get("[data-test=node-start]").trigger("click")
  await vi.waitFor(() => expect(bar.text()).toBe(""))
  expect(room()).toBe("")
  bar.unmount()
})
