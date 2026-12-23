import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import ConfirmCard from "./ConfirmCard.vue"

beforeEach(() => setActivePinia(createPinia()))

describe("ConfirmCard", () => {
  it("runs the answer that is picked, the first one by default", async () => {
    const keep = { id: "keep", label: "Keep", lines: ["splits in two"], run: vi.fn() }
    const all = { id: "subtree", label: "All", lines: ["· low"], run: vi.fn() }
    const request = { title: "Remove?", lines: [], confirmLabel: "Remove", choices: [keep, all] }
    const wrapper = mount(ConfirmCard, { props: { request } })
    expect(wrapper.text()).toContain("splits in two")
    expect(wrapper.text()).not.toContain("low")

    await wrapper.find("[data-test='confirm-run']").trigger("click")
    await flushPromises()
    expect(keep.run).toHaveBeenCalledOnce()

    await wrapper.find("[data-test='confirm-choice-subtree']").setValue()
    expect(wrapper.text()).toContain("· low")
    await wrapper.find("[data-test='confirm-run']").trigger("click")
    await flushPromises()
    expect(all.run).toHaveBeenCalledOnce()
    expect(keep.run).toHaveBeenCalledOnce()
    expect(wrapper.emitted("done")).toHaveLength(2)
  })
})
