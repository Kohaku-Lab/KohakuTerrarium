import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/components/session-v2/model/useSessionDrives", () => ({
  useSessionDrives: () => ({ store: drives }),
}))
const drives = vi.hoisted(() => ({ order: ["d1"], loaded: true }))
vi.mock("@/components/shell/touch/waiting/useWaiting", () => ({
  useWaiting: () => ({ items: { value: [{ key: "1", sessionId: "g1", who: "worker" }] } }),
}))
vi.mock("@/stores/graph/live", () => ({
  useGraphLiveStore: () => ({ model: {}, acquire: vi.fn(), release: vi.fn() }),
}))
vi.mock("@/components/lab/model/labSessions", () => ({ buildSessions: () => [] }))

import InsideSheet from "./InsideSheet.vue"
import { awayInstance } from "@/components/session-v2/model/sessionModel"
import { PHONE_INSTANCE, mountInSession, phoneChat } from "@/components/session-v2/phone/phoneHost"

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
})

function open(options) {
  const host = mountInSession(InsideSheet, options)
  host.ctx.openSheet("inside")
  return { ...host, at: (name) => host.wrapper.find(`[data-test='${name}']`) }
}

describe("InsideSheet", () => {
  it("lists the creatures and channels; a row leads to its conversation", async () => {
    const { at, ctx, chat } = open()
    expect(at("inside-creature-worker").text()).toContain("waits for you")
    expect(at("inside-creature-lead").text()).toContain("codex/gpt-6@reasoning=high")
    expect(at("inside-creature-lead").attributes("aria-current")).toBe("true")
    await at("inside-channel-tasks").trigger("click")
    expect(chat.activeTab).toBe("ch:tasks")
    expect(ctx.layers.value).toEqual([])
  })

  it("opens a creature, a tool and a page over itself", async () => {
    const { at, ctx } = open()
    await at("inside-about-worker").trigger("click")
    expect(ctx.sheet.value).toEqual({ kind: "agent", payload: { name: "worker" } })
    ctx.backSheet()
    await at("inside-tile-jobs").trigger("click")
    expect(ctx.widget.value).toBe("jobs")
    ctx.backSheet()
    await at("inside-tool-terminal").trigger("click")
    expect(ctx.side.value.kind).toBe("terminal")
    ctx.closeSide()
    await at("inside-tool-status").trigger("click")
    expect(ctx.tab.value).toBe("status")
    ctx.closeSide()
    expect(ctx.sheet.value.kind).toBe("inside")
  })

  it("counts what is in the session", () => {
    const chat = phoneChat({ runningJobs: { j: { name: "bash", tab: "worker", startedAt: 1 } } })
    const { at } = open({ chat })
    expect(at("inside-tile-jobs").text()).toContain("1")
    expect(at("inside-tile-drives").text()).toContain("1")
  })

  it("says that it loads, with no number that is not known yet", () => {
    const instance = { id: "g1", creatures: [], creature_count: 10, channels: [] }
    drives.loaded = false
    drives.order = []
    const { at, wrapper } = open({ instance })
    drives.loaded = true
    drives.order = ["d1"]
    expect(at("inside-loading").text()).toBe("Loading…")
    expect(at("inside-tile-drives").text()).toContain("–")
    expect(at("inside-tile-jobs").text()).toContain("–")
    expect(wrapper.text()).toMatch(/Creatures 10/)
    expect(wrapper.text()).not.toMatch(/(Creatures|Channels) 0/)
  })

  it("offers nothing that needs the machine while that is away", async () => {
    const { at, ctx } = open({ instance: awayInstance(PHONE_INSTANCE) })
    ctx.column.actions.value = { compact: vi.fn(), clear: vi.fn() }
    await flushPromises()
    expect(at("inside-creature-worker").text()).toContain("away")
    expect(at("inside-creature-worker").text()).not.toContain("waits for you")
    expect(at("inside-compact").attributes("disabled")).toBeDefined()
    expect(at("inside-stop").exists()).toBe(false)
  })

  it("compacts through the open conversation, which must be loaded, and asks to stop the session", async () => {
    const { at, ctx, wrapper } = open()
    expect(at("inside-compact").attributes("disabled")).toBeDefined()
    const compact = vi.fn()
    ctx.column.actions.value = { compact, clear: vi.fn() }
    await flushPromises()
    await at("inside-compact").trigger("click")
    expect(compact).toHaveBeenCalledOnce()
    expect(ctx.layers.value).toEqual([])
    await at("inside-stop").trigger("click")
    expect(wrapper.findComponent(InsideSheet).emitted("stop")).toHaveLength(1)
  })
})
