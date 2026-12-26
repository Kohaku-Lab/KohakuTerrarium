import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { nextTick } from "vue"

const { restart, restartBackend, supports } = vi.hoisted(() => ({
  restart: vi.fn(),
  restartBackend: vi.fn(),
  supports: vi.fn(),
}))
vi.mock("@/features/update/appUpdateApi", () => ({ appUpdateAPI: { restart } }))
vi.mock("@/platform/desktop/hostBridge", async (original) => ({
  ...(await original()),
  hostSupports: supports,
  restartBackend,
}))

import ReplacedBar from "./ReplacedBar.vue"
import { useNodeProcessStore } from "@/state/machines/nodeProcess"

let bar
const tell = async (replaced) => {
  useNodeProcessStore().status = { separate: false, state: "ready", replaced }
  await nextTick()
}
const has = (name) => bar.find(`[data-test=replaced-${name}]`).exists()

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  supports.mockReturnValue(false)
  restart.mockResolvedValue({ ok: true })
  bar = mount(ReplacedBar)
})
afterEach(() => bar.unmount())

it("offers a newer KT until it is put off, and again for the next one", async () => {
  await tell(null)
  expect(has("bar")).toBe(false)
  await tell({ version: "3.0.1", harmed: false, restarts: true })
  expect(bar.text()).toContain("3.0.1")
  await bar.get("[data-test=replaced-later]").trigger("click")
  expect(has("bar")).toBe(false)
  await tell({ version: "3.0.2", harmed: false, restarts: true })
  await bar.get("[data-test=replaced-restart]").trigger("click")
  expect(restart).toHaveBeenCalledTimes(1)
})

it("stays while files are gone, and has no button where nothing can be started", async () => {
  await tell({ version: "3.0.1", harmed: true, restarts: false })
  expect([has("bar"), has("later"), has("restart")]).toEqual([true, false, false])
  await tell({ version: "", harmed: true, restarts: false })
  expect([has("bar"), has("restart")]).toEqual([true, false])
})

it("has the desktop app start its own server again", async () => {
  supports.mockImplementation((name) => name === "restart_backend")
  await tell({ version: "3.0.1", harmed: true, restarts: false })
  await bar.get("[data-test=replaced-restart]").trigger("click")
  expect(restartBackend).toHaveBeenCalledTimes(1)
  expect(restart).not.toHaveBeenCalled()
})
