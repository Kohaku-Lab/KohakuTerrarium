import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"
import { nextTick } from "vue"

import DraftViewer from "./DraftViewer.vue"

const draft = (text, kind = "page") => ({ kind, title: "Plan", text })
beforeEach(() => setActivePinia(createPinia()))

describe("DraftViewer", () => {
  it("shows source as it grows and keeps its end in view until the user scrolls away", async () => {
    const wrapper = mount(DraftViewer, { props: { draft: draft("<h1>") } })
    const el = wrapper.find("[data-test='file-code']").element
    Object.defineProperty(el, "scrollHeight", { value: 900 })
    Object.defineProperty(el, "clientHeight", { value: 300 })
    await wrapper.setProps({ draft: draft("<h1>Plan") })
    await nextTick()
    expect(wrapper.text()).toContain("<h1>Plan")
    expect(el.scrollTop).toBe(900)

    el.scrollTop = 100
    await wrapper.find("[data-test='file-code']").trigger("scroll")
    await wrapper.setProps({ draft: draft("<h1>Plan</h1>") })
    await nextTick()
    expect(el.scrollTop).toBe(100)
    el.scrollTop = 580
    await wrapper.find("[data-test='file-code']").trigger("scroll")
    await wrapper.setProps({ draft: draft("<h1>Plan</h1><p>") })
    await nextTick()
    expect(el.scrollTop).toBe(900)
  })

  it("shows a document as it reads and never runs a page", () => {
    const doc = mount(DraftViewer, { props: { draft: draft("# Late\n\ntext", "doc") } })
    expect(doc.find("h1").text()).toBe("Late")
    const page = mount(DraftViewer, { props: { draft: draft("<script>x()</scr" + "ipt>") } })
    expect(page.find("iframe").exists()).toBe(false)
    expect(page.find("script").exists()).toBe(false)
  })
  it("draws a picture as far as it is written, and its source until there is one", () => {
    const start = "<svg viewBox='0 0 4 4' onload='x()'><circle r='2'/><path d='M0 "
    const image = mount(DraftViewer, { props: { draft: draft(start, "image") } })
    const src = image.find("[data-test='pearl-draft-image']").attributes("src")
    const svg = decodeURIComponent(src.split(",")[1])
    expect(svg).toMatch(/<circle[^>]*>.*<\/svg>$/)
    expect(svg).not.toContain("path")
    const early = mount(DraftViewer, { props: { draft: draft("<sv", "image") } })
    expect(early.text()).toContain("<sv")
  })
})
