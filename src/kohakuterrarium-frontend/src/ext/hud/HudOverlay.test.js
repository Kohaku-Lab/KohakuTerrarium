import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const { listActive, getActive, focusSession, openSessionScope } = vi.hoisted(() => ({
  listActive: vi.fn(),
  getActive: vi.fn(),
  focusSession: vi.fn(),
  openSessionScope: vi.fn(),
}))

vi.mock("@/platform/api/api", () => ({ sessionAPI: { listActive, getActive } }))
vi.mock("@/platform/desktop/hostBridge", () => ({ focusSession }))
vi.mock("@/features/attention/attentionNavigation", () => ({ openSessionScope }))
vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({ t: (key, params = {}) => (params.name ? `${key}:${params.name}` : key) }),
}))

import { OVERLAY_MODE_INJECT_KEY } from "@/ext/kinds/keys"

import HudOverlay from "./HudOverlay.vue"

function mountHud(mode) {
  return mount(HudOverlay, { global: { provide: { [OVERLAY_MODE_INJECT_KEY]: mode } } })
}

beforeEach(() => {
  setActivePinia(createPinia())
  listActive.mockReset()
  getActive.mockReset()
  focusSession.mockReset()
  openSessionScope.mockReset()
  listActive.mockResolvedValue([
    { session_id: "idle", running: false },
    { session_id: "busy", running: true },
  ])
  getActive.mockImplementation(async (id) => ({
    session_id: id,
    name: id === "busy" ? "Build" : "Notes",
    creatures: [
      { name: "root", running: id === "busy", token_usage: { total: id === "busy" ? 2500 : 10 } },
    ],
  }))
})

afterEach(() => vi.restoreAllMocks())

describe("HudOverlay", () => {
  it("lists working sessions first with their creatures and token counts", async () => {
    const wrapper = mountHud("window")
    await flushPromises()

    const rows = wrapper.findAll("[data-hud-session]")
    expect(rows.map((row) => row.find("span span:nth-child(2)").text())).toEqual(["Build", "Notes"])
    expect(rows[0].text()).toContain("2.5K")
    expect(rows[0].findAll("[data-hud-creature]")).toHaveLength(1)
    wrapper.unmount()
  })

  it("follows the sessions it shows, and lets go of one that ended", async () => {
    vi.useFakeTimers()
    const wrapper = mountHud("window")
    await flushPromises()
    getActive.mockImplementation(async (id) => ({
      session_id: id,
      name: id,
      creatures: [{ name: "root", running: true, token_usage: { total: 7000 } }],
    }))
    await vi.advanceTimersByTimeAsync(4100)
    expect(wrapper.text()).toContain("7K")
    listActive.mockResolvedValue([{ session_id: "busy", running: true }])
    await vi.advanceTimersByTimeAsync(4100)
    expect(wrapper.findAll("[data-hud-session]")).toHaveLength(1)
    getActive.mockClear()
    await vi.advanceTimersByTimeAsync(4100)
    expect(getActive.mock.calls.map(([id]) => id)).not.toContain("idle")
    wrapper.unmount()
    listActive.mockClear()
    await vi.advanceTimersByTimeAsync(9000)
    expect(listActive).not.toHaveBeenCalled()
    vi.useRealTimers()
  })

  it("asks the shell to show the session from a desktop window, and opens the tab itself in the app", async () => {
    const windowed = mountHud("window")
    await flushPromises()
    await windowed.findAll("[data-hud-session]")[0].trigger("click")
    expect(focusSession).toHaveBeenCalledWith("busy")
    expect(openSessionScope).not.toHaveBeenCalled()
    windowed.unmount()

    const inline = mountHud("app")
    await flushPromises()
    await inline.findAll("[data-hud-session]")[1].trigger("click")
    expect(openSessionScope).toHaveBeenCalledWith("idle")
    inline.unmount()
  })

  it("says so when nothing runs or the backend cannot be reached", async () => {
    listActive.mockResolvedValue([])
    const empty = mountHud("window")
    await flushPromises()
    expect(empty.find("[data-hud-empty]").exists()).toBe(true)
    empty.unmount()

    listActive.mockRejectedValue(new Error("down"))
    const down = mountHud("window")
    await flushPromises()
    expect(down.find("[data-hud-error]").exists()).toBe(true)
    down.unmount()
  })
})
