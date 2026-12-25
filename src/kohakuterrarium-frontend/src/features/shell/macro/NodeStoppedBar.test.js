import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, expect, it, vi } from "vitest"
import { nextTick } from "vue"

import DiskFullBar from "./DiskFullBar.vue"
import NodeStoppedBar from "./NodeStoppedBar.vue"
import { useNodeProcessStore } from "@/state/machines/nodeProcess"

const AT = new Date(2026, 0, 5, 14, 20).getTime() / 1000
const STOPPED = { separate: true, state: "stopped", next_try: AT }
const get = vi.hoisted(() => vi.fn())
const start = vi.hoisted(() => vi.fn())
const restart = vi.hoisted(() => vi.fn())
vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  ownNodeAPI: { get, start, restart },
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

it("offers a restart once the creatures have not answered for long, not while they are busy", async () => {
  setActivePinia(createPinia())
  const busy = { separate: true, state: "busy", since: AT }
  restart.mockResolvedValue({ separate: true, state: "restarting" })
  const bar = mount(NodeStoppedBar)
  const node = useNodeProcessStore()
  node.status = busy
  await nextTick()
  expect(bar.text()).toBe("")
  node.status = { ...busy, hangs: true }
  await nextTick()
  expect(bar.text()).toContain("14:20")
  await bar.get("[data-test=node-hangs-restart]").trigger("click")
  await vi.waitFor(() => expect(bar.text()).toBe(""))
  bar.unmount()
})

it("says that the disk is full until there is room, and leaves the place to a stopped process", async () => {
  setActivePinia(createPinia())
  vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(34)
  const bar = mount(DiskFullBar)
  const node = useNodeProcessStore()
  const look = async (now) => {
    get.mockResolvedValue(now)
    await node.refresh()
    await nextTick()
    return bar.find("[data-test=disk-full]").exists()
  }
  const ready = { separate: true, state: "ready" }
  expect(await look(ready)).toBe(false)
  expect(await look({ ...ready, disk_full: true })).toBe(true)
  expect(room()).toBe("34px")
  expect(await look({ ...STOPPED, disk_full: true })).toBe(false)
  expect(await look({ ...ready, disk_full: true })).toBe(true)
  expect(await look({ ...ready, disk_full: false })).toBe(false)
  expect(room()).toBe("")
  bar.unmount()
})
