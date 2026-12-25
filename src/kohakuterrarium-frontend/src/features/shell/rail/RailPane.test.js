import { parse } from "@vue/compiler-sfc"
import { baseParse } from "@vue/compiler-dom"
import { shallowMount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it } from "vitest"

import RailPane from "./RailPane.vue"
import { _resetRailViewForTests } from "./useRailView"
import source from "./RailPane.vue?raw"

const root = baseParse(parse(source).descriptor.template.content)

function elements(node) {
  return (node.children || []).filter((child) => child.type === 1)
}

function descendants(node) {
  return elements(node).flatMap((child) => [child, ...descendants(child)])
}

describe("RailPane scroll layout", () => {
  it("reserves the resize grip outside the scroll viewport and still resizes from it", async () => {
    setActivePinia(createPinia())
    const widthKey = "kt.rail.width"
    const previous = localStorage.getItem(widthKey)
    const collapsed = localStorage.getItem("kt.rail.collapsed")
    localStorage.setItem(widthKey, "240")
    localStorage.removeItem("kt.rail.collapsed")
    const w = shallowMount(RailPane)
    const handle = w.get(".cursor-col-resize")
    try {
      expect(handle.classes()).toEqual(expect.arrayContaining(["right-0", "w-[4px]"]))
      expect(w.get(".overflow-y-auto").element.contains(handle.element)).toBe(false)
      expect(
        w
          .get(".overflow-y-auto")
          .classes()
          .some((c) => /cursor/.test(c)),
      ).toBe(false)
      await handle.trigger("pointerdown", { pointerId: 1, clientX: 240 })
      document.dispatchEvent(
        new PointerEvent("pointermove", { pointerId: 1, clientX: 276, bubbles: true }),
      )
      document.dispatchEvent(new PointerEvent("pointerup", { pointerId: 1, bubbles: true }))
      await w.vm.$nextTick()
      expect(w.element.style.width).toBe("276px")
      expect(localStorage.getItem(widthKey)).toBe("276")
      await handle.trigger("dblclick")
      expect(w.element.style.width).toBe("240px")
    } finally {
      w.unmount()
      for (const [key, value] of [
        [widthKey, previous],
        ["kt.rail.collapsed", collapsed],
      ]) {
        if (value == null) localStorage.removeItem(key)
        else localStorage.setItem(key, value)
      }
    }
  })
})

describe("RailPane projects and the Projects / Running view switch", () => {
  const navs = descendants(root).filter((node) => node.tag === "nav")

  it("puts the switch between the nav and one of the two lists, never both, and offers Projects in the strip", () => {
    const tags = descendants(navs[1])
      .map((n) => n.tag)
      .filter((tag) => ["RailNav", "RailProjects", "RailRunning"].includes(tag))
    expect(tags).toEqual(["RailNav", "RailProjects", "RailRunning"])
    const projectsNode = descendants(navs[1]).find((n) => n.tag === "RailProjects")
    const runningNode = descendants(navs[1]).find((n) => n.tag === "RailRunning")
    const directive = (node, name) => node.props.find((p) => p.type === 7 && p.name === name)
    expect(directive(projectsNode, "if")).toBeTruthy()
    expect(directive(runningNode, "else")).toBeTruthy()
    const strip = descendants(navs[0]).find((n) =>
      n.props.some((p) => p.name === "data-test" && p.value?.content === "rail-strip-projects"),
    )
    expect(strip).toBeTruthy()
  })
})

describe("RailPane switches the rail list and remembers the choice", () => {
  const VIEW_KEY = "kt.rail.view"
  const mountPane = () =>
    shallowMount(RailPane, {
      global: { stubs: { BrandMark: true } },
    })

  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.setItem("kt.rail.collapsed", "0")
    localStorage.removeItem(VIEW_KEY)
    _resetRailViewForTests()
  })
  afterEach(() => localStorage.removeItem(VIEW_KEY))

  it("shows Projects by default and switches to Running and back", async () => {
    const wrapper = mountPane()
    expect(wrapper.find('[data-test="rail-view-switch"]').exists()).toBe(true)
    expect(wrapper.find("rail-projects-stub").exists()).toBe(true)
    expect(wrapper.find("rail-running-stub").exists()).toBe(false)
    await wrapper.find('[data-test="rail-view-running"]').trigger("click")
    expect(wrapper.find("rail-running-stub").exists()).toBe(true)
    expect(wrapper.find("rail-projects-stub").exists()).toBe(false)
    await wrapper.find('[data-test="rail-view-projects"]').trigger("click")
    expect(wrapper.find("rail-projects-stub").exists()).toBe(true)
    wrapper.unmount()
  })

  it("remembers the Running view across remount through localStorage", async () => {
    const first = mountPane()
    await first.find('[data-test="rail-view-running"]').trigger("click")
    expect(localStorage.getItem(VIEW_KEY)).toBe("running")
    first.unmount()

    setActivePinia(createPinia())
    _resetRailViewForTests()
    const second = mountPane()
    expect(second.find("rail-running-stub").exists()).toBe(true)
    second.unmount()
  })
})

describe("RailPane in the shell", () => {
  afterEach(() => localStorage.removeItem("kt.rail.collapsed"))

  it("collapses to the icon strip when the pref says so", () => {
    setActivePinia(createPinia())
    localStorage.setItem("kt.rail.collapsed", "1")
    const wrapper = shallowMount(RailPane, { global: { stubs: { BrandMark: true } } })
    expect(wrapper.find("[data-test='rail-collapsed']").exists()).toBe(true)
  })
})
