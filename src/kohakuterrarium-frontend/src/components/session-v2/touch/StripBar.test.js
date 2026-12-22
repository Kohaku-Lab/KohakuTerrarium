import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import StripBar from "./StripBar.vue"
import { mountInSession, phoneChat } from "@/components/session-v2/phone/phoneHost"

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
})
afterEach(() => vi.useRealTimers())

describe("StripBar", () => {
  it("has a tab for every creature and channel; a tap changes the conversation and opens nothing", async () => {
    const { wrapper, ctx, chat } = mountInSession(StripBar, { props: { waiting: ["worker"] } })
    const tabs = wrapper.findAll("[role='tab']")
    expect(tabs.map((b) => b.attributes("data-test"))).toEqual([
      "strip-tab-root",
      "strip-tab-worker",
      "strip-tab-ch:tasks",
    ])
    expect(tabs[0].text()).toContain("lead")
    expect(tabs[1].find(".i-carbon-warning-alt").exists()).toBe(true)
    expect(tabs[1].text()).toContain("3")
    await tabs[2].trigger("click")
    expect(chat.activeTab).toBe("ch:tasks")
    expect(ctx.layers.value).toEqual([])
  })

  it("does not take the focus from the composer", () => {
    const { wrapper } = mountInSession(StripBar)
    const press = new MouseEvent("mousedown", { bubbles: true, cancelable: true })
    wrapper.find("[data-test='strip-tab-worker']").element.dispatchEvent(press)
    expect(press.defaultPrevented).toBe(true)
  })

  it("tells about a held creature without changing to it; a channel has nothing to tell", async () => {
    vi.useFakeTimers()
    const { wrapper, ctx, chat } = mountInSession(StripBar)
    const hold = async (key) => {
      const tab = wrapper.find(`[data-test='strip-tab-${key}']`)
      await tab.trigger("pointerdown", { clientX: 5, clientY: 5 })
      vi.advanceTimersByTime(600)
      await tab.trigger("pointerup")
      await tab.trigger("click")
    }
    await hold("worker")
    expect(ctx.sheet.value).toEqual({ kind: "agent", payload: { name: "worker" } })
    expect(chat.activeTab).toBe("root")
    ctx.closeSheet()
    await hold("ch:tasks")
    expect(ctx.sheet.value).toBeNull()
    expect(chat.activeTab).toBe("ch:tasks")
  })

  it("shows the running job of a lone creature and leads to the jobs", async () => {
    const instance = { id: "g1", graph_id: "g1", creatures: [{ name: "lead" }], channels: [] }
    const runningJobs = { j1: { name: "bash", tab: "root", startedAt: Date.now() - 65000 } }
    const { wrapper, ctx, chat } = mountInSession(StripBar, {
      instance,
      chat: phoneChat({ tabs: ["root"], runningJobs }),
    })
    const now = () => wrapper.find("[data-test='strip-now']")
    expect(now().text()).toMatch(/bash.*1m 5s/)
    expect(wrapper.find("[data-test='strip-jobs']").text()).toBe("1")
    await now().trigger("click")
    expect(ctx.widget.value).toBe("jobs")
    chat.runningJobs = {}
    await flushPromises()
    expect(now().text()).not.toContain("bash")
  })
})
