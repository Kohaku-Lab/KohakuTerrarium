import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { h } from "vue"

vi.mock("@/composables/useDensity", () => ({ useDensity: () => ({ isCompact: { value: true } }) }))
vi.mock("@/components/session-v2/model/registry", () => {
  const view = (name) => ({ render: () => h("i", { "data-test": `view-${name}` }) })
  return {
    WIDGETS: { usage: view("usage"), jobs: view("desktop-jobs") },
    SIDES: { file: view("file"), subagent: view("subagent") },
    TABS: { status: view("status") },
  }
})
vi.mock("@/components/session-v2/touch/registry", () => ({
  TOUCH_WIDGETS: { jobs: { render: () => h("i", { "data-test": "view-jobs" }) } },
  TOUCH_TABS: {},
  TOUCH_PAGES: {
    job: {
      props: ["payload"],
      emits: ["back"],
      render() {
        const onClick = () => this.$emit("back")
        return h("button", { "data-test": "own-page", onClick }, this.payload.id)
      },
    },
  },
}))
vi.mock("@/components/session-v2/touch/InsideSheet.vue", async () => {
  const { default: AppSheet } = await import("@/components/common/sheet/AppSheet.vue")
  return { default: { render: () => h(AppSheet, { testId: "inside-sheet" }) } }
})

import TouchLayers from "./TouchLayers.vue"
import { mountInSession } from "@/components/session-v2/phone/phoneHost"

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
})

const has = (wrapper, name) => wrapper.find(`[data-test='${name}']`).exists()

describe("TouchLayers", () => {
  it("goes back from a file to the view it was opened from, then to the chat", async () => {
    const { wrapper, ctx } = mountInSession(TouchLayers)
    const back = async () => {
      const buttons = wrapper.findAll("[data-test='touch-back']")
      await buttons[buttons.length - 1].trigger("click")
      await flushPromises()
    }
    const subagent = { kind: "subagent", payload: { job: "j1" } }
    ctx.openSide(subagent.kind, subagent.payload)
    ctx.openSide("file", { path: "src/limiter/a.py", back: subagent })
    await flushPromises()
    expect(wrapper.text()).toContain("a.py")
    await back()
    expect(ctx.side.value).toEqual(subagent)
    await back()
    expect(ctx.side.value).toBeNull()
  })

  it("keeps the sheet mounted but unseen under the page opened from it, and the page above it", async () => {
    const { wrapper, ctx } = mountInSession(TouchLayers, { stubs: { teleport: false } })
    const at = (name) => document.querySelector(`[data-test='${name}']`)
    ctx.openSheet("inside")
    await flushPromises()
    const sheet = at("inside-sheet")
    ctx.setTab("status")
    await flushPromises()
    const page = at("phone-tab-status")
    expect(page.querySelector("[data-test='view-status']")).not.toBeNull()
    expect(at("inside-sheet")).toBe(sheet)
    expect(sheet.style.display).toBe("none")
    expect(Number(page.style.zIndex)).toBeGreaterThan(Number(sheet.style.zIndex))
    expect(Number(page.style.zIndex)).toBeLessThan(2000)
    ctx.closeSide()
    await flushPromises()
    expect(at("phone-tab-status")).toBeNull()
    expect(at("inside-sheet")).toBe(sheet)
    expect(sheet.style.display).toBe("")
    wrapper.unmount()
  })

  it("shows a widget as a sheet with a way back to the one before it, and closes the run at once", async () => {
    const { wrapper, ctx } = mountInSession(TouchLayers)
    ctx.openSheet("inside")
    ctx.openWidget("jobs")
    await flushPromises()
    expect([has(wrapper, "view-jobs"), has(wrapper, "inside-sheet")]).toEqual([true, false])
    await wrapper.find("[data-test='sheet-back']").trigger("click")
    expect(has(wrapper, "inside-sheet")).toBe(true)
    ctx.openWidget("jobs")
    await flushPromises()
    await wrapper.find("[data-test='sheet-close']").trigger("click")
    expect(ctx.layers.value).toEqual([])
  })

  it("draws a widget and a page of its own where the phone has one, else the shared one", async () => {
    const { wrapper, ctx } = mountInSession(TouchLayers)
    ctx.openWidget("jobs")
    await flushPromises()
    expect([has(wrapper, "view-jobs"), has(wrapper, "view-desktop-jobs")]).toEqual([true, false])
    ctx.openSide("job", { id: "bash_1" })
    await flushPromises()
    expect([wrapper.find("[data-test='own-page']").text(), has(wrapper, "phone-side")]).toEqual([
      "bash_1",
      false,
    ])
    await wrapper.find("[data-test='own-page']").trigger("click")
    expect([has(wrapper, "own-page"), has(wrapper, "view-jobs")]).toEqual([false, true])
    ctx.closeSheet()
    ctx.openWidget("usage")
    await flushPromises()
    expect(has(wrapper, "view-usage")).toBe(true)
  })
})
