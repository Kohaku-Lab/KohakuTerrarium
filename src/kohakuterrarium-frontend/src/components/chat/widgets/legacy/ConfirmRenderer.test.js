import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import ConfirmRenderer from "./ConfirmRenderer.vue"

const OPTIONS = [
  { id: "allow_once", label: "Allow once" },
  { id: "deny", label: "Deny" },
]

function show(spec, resolution = null) {
  return mount(ConfirmRenderer, {
    props: { widget: { spec: { options: OPTIONS, ...spec }, resolution }, host: { send: vi.fn() } },
  })
}

/** Give every element the box of a detail `content` px tall in a view of `view` px. */
function layout({ content, view, top = 0 }) {
  vi.spyOn(HTMLElement.prototype, "scrollHeight", "get").mockReturnValue(content)
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(view)
  vi.spyOn(HTMLElement.prototype, "scrollTop", "get").mockImplementation(() => top)
  return (value) => (top = value)
}

beforeEach(() => setActivePinia(createPinia()))
afterEach(() => vi.restoreAllMocks())

describe("ConfirmRenderer detail", () => {
  it("holds the whole detail, line breaks kept", () => {
    const detail = `command: ${"x".repeat(5000)}\npath: /end`
    expect(show({ detail }).get('[data-test="confirm-detail"]').element.textContent).toBe(detail)
  })

  it("says there is more below until the end is reached", async () => {
    const scrollTo = layout({ content: 900, view: 200 })
    const w = show({ detail: "long" })
    await w.vm.$nextTick()
    expect(w.find('[data-test="confirm-detail-more"]').exists()).toBe(true)
    scrollTo(700)
    await w.get('[data-test="confirm-detail"]').trigger("scroll")
    expect(w.find('[data-test="confirm-detail-more"]').exists()).toBe(false)
  })

  it("adds no hint when all of it is in view", async () => {
    layout({ content: 100, view: 100 })
    const w = show({ detail: "short" })
    await w.vm.$nextTick()
    expect(w.find('[data-test="confirm-detail-more"]').exists()).toBe(false)
  })
})
