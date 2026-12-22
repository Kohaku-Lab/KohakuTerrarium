import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/composables/useDensity", () => ({ useDensity: () => ({ isCompact: { value: true } }) }))
vi.mock("@/components/session-v2/model/registry", () => ({
  WIDGETS: {},
  SIDES: { file: { render: () => null }, subagent: { render: () => null } },
}))

import PhoneOverlays from "./PhoneOverlays.vue"
import { mountInSession } from "./phoneHost"

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
})

describe("PhoneOverlays side page", () => {
  it("goes back to the view a file was opened from, then to the tab", async () => {
    const { wrapper, ctx } = mountInSession(PhoneOverlays)
    const page = () => document.querySelector("[data-test=phone-side]") || wrapper.element
    const back = async () => {
      const button =
        document.querySelector("[data-test=phone-page-back]") ||
        wrapper.find("[data-test=phone-page-back]").element
      button.click()
      await flushPromises()
    }
    const subagent = { kind: "subagent", payload: { job: "j1" } }
    ctx.openSide(subagent.kind, subagent.payload)
    ctx.openSide("file", { path: "src/limiter/a.py", back: subagent })
    await flushPromises()
    expect(page().textContent).toContain("a.py")
    await back()
    expect(ctx.side.value).toEqual(subagent)
    await back()
    expect(ctx.side.value).toBeNull()
  })
})
