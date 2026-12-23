// The delivery banner's DOM contract; jsdom does not measure wrapping.
import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"

import MessageRow from "./MessageRow.vue"
import { backgroundResultFields } from "@/features/chat/message/backgroundResult"

function mountBanner(frame) {
  const message = { id: "bgres_1", role: "bg_result", ...backgroundResultFields(frame) }
  return mount(MessageRow, {
    props: { message, messageIdx: 0, tabId: "main" },
    global: { plugins: [createPinia()] },
  })
}

describe("MessageRow background result banner", () => {
  beforeEach(() => setActivePinia(createPinia()))

  it("names a single result in full, with nothing to expand", () => {
    const wrapper = mountBanner({ kind: "tool", label: "bash[6ebd80]", job_id: "bash_6ebd80" })
    expect(wrapper.text()).toContain("bash[6ebd80]")
    expect(wrapper.find('[data-test="bg-result-toggle"]').exists()).toBe(false)
  })

  it("collapses several results to counts and lists them on demand", async () => {
    const labels = ["bash[6ebd80]", "read[fbce44]", "read[0e88b3]", "write[53aa41]", "read[db38c4]"]
    const wrapper = mountBanner({ kind: "tool", labels, label: labels.join(", ") })
    const toggle = wrapper.find('[data-test="bg-result-toggle"]')
    const collapsed = toggle.text().replace(/\s+/g, " ")
    expect(collapsed).toContain("5")
    expect(collapsed).toContain("read ×3")
    expect(collapsed).toContain("bash ×1")
    expect(collapsed.indexOf("read ×3")).toBeLessThan(collapsed.indexOf("bash ×1"))
    expect(wrapper.text()).not.toContain("fbce44")
    expect(wrapper.html()).not.toContain("shrink-0")

    await toggle.trigger("click")
    const listed = wrapper.findAll('[data-test="bg-result-list"] span').map((el) => el.text())
    expect(listed).toEqual(labels)
    await toggle.trigger("click")
    expect(wrapper.find('[data-test="bg-result-list"]').exists()).toBe(false)
  })

  it("folds the groups past the cap into a remainder", () => {
    const labels = ["a", "b", "c", "d", "e", "f"].map((name) => `${name}[00000${name}]`)
    const wrapper = mountBanner({ kind: "mixed", labels })
    const collapsed = wrapper.find('[data-test="bg-result-toggle"]').text().replace(/\s+/g, " ")
    expect(collapsed).toContain("d ×1")
    expect(collapsed).not.toContain("e ×1")
    expect(collapsed).toContain("+2")
  })

  it("splits the joined label of a frame recorded without its label list", () => {
    const wrapper = mountBanner({ kind: "tool", label: "bash[aaaaaa], read[bbbbbb], read[cccccc]" })
    const collapsed = wrapper.find('[data-test="bg-result-toggle"]').text().replace(/\s+/g, " ")
    expect(collapsed).toContain("read ×2")
    expect(collapsed).toContain("bash ×1")
  })
})
