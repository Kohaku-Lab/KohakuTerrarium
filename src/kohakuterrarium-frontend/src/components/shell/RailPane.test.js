import { parse } from "@vue/compiler-sfc"
import { baseParse } from "@vue/compiler-dom"
import { shallowMount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it } from "vitest"

import RailPane from "./RailPane.vue"
import { setAppMode } from "./rail/useAppMode"
import { _resetRailViewForTests } from "./rail/useRailView"
import source from "./RailPane.vue?raw"

const root = baseParse(parse(source).descriptor.template.content)

function elements(node) {
  return (node.children || []).filter((child) => child.type === 1)
}

function classes(node) {
  return (node.props.find((prop) => prop.name === "class")?.value?.content || "").split(/\s+/)
}

function descendants(node) {
  return elements(node).flatMap((child) => [child, ...descendants(child)])
}

it("has the desktop chip beside Settings, in the open and the collapsed rail", async () => {
  setActivePinia(createPinia())
  localStorage.removeItem("kt.rail.collapsed")
  const wrapper = shallowMount(RailPane)
  const settings = () => wrapper.get("[data-test='rail-settings']").element
  expect(settings().nextElementSibling.tagName).toBe("DESKTOP-STATUS-CHIP-STUB")
  await wrapper.get("[data-test='rail-collapse']").trigger("click")
  const strip = wrapper.get("[data-test='rail-collapsed']")
  expect(strip.findComponent({ name: "DesktopStatusChip" }).props("iconOnly")).toBe(true)
  await wrapper.get("[data-test='rail-expand']").trigger("click")
  wrapper.unmount()
})

describe("RailPane scroll layout", () => {
  it("contains every navigation group in one bounded scroll viewport", () => {
    const viewports = descendants(root).filter((node) => classes(node).includes("overflow-y-auto"))
    expect(viewports).toHaveLength(1)
    const viewport = viewports[0]
    expect(classes(viewport)).toEqual(expect.arrayContaining(["flex-1", "min-h-0"]))
    expect(descendants(viewport).map((node) => node.tag)).toEqual(
      expect.arrayContaining(["RailNav", "RailProjects"]),
    )
    expect(descendants(viewport).map((node) => node.tag)).not.toContain("RailGroupPinned")
    expect(descendants(viewport).map((node) => node.tag)).not.toContain("RailAppSwitch")
    expect(descendants(viewport).map((node) => node.tag)).not.toContain("HostStatusChip")
    expect(descendants(viewport).map((node) => node.tag)).not.toContain("BrandMark")
  })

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
      expect(w.get(".overflow-y-auto").classes()).toContain("mr-[12px]")
      expect(
        w
          .get(".overflow-y-auto")
          .classes()
          .some((c) => /cursor/.test(c)),
      ).toBe(false)
      await handle.trigger("pointerdown", { clientX: 240 })
      document.dispatchEvent(new MouseEvent("pointermove", { clientX: 276 }))
      document.dispatchEvent(new MouseEvent("pointerup"))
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

  it("keeps the brand and footer from shrinking when the navigation overflows", () => {
    const nav = descendants(root).find(
      (node) => node.tag === "nav" && descendants(node).some((child) => child.tag === "RailNav"),
    )
    const fixedRows = elements(nav).filter(
      (node) =>
        descendants(node).some((child) =>
          ["BrandMark", "HostStatusChip", "button"].includes(child.tag),
        ) || node.tag === "RailAppSwitch",
    )
    for (const row of fixedRows.filter((node) => !classes(node).includes("overflow-y-auto"))) {
      expect(classes(row)).toContain("shrink-0")
    }
  })
})

describe("RailPane collapse", () => {
  const navs = descendants(root).filter((node) => node.tag === "nav")
  const directive = (node, name) => node.props.find((p) => p.type === 7 && p.name === name)

  it("renders the icon strip when collapsed and the full rail otherwise", () => {
    expect(navs).toHaveLength(2)
    expect(directive(navs[0], "if")?.exp.content).toBe("isCollapsed")
    expect(directive(navs[1], "else")).toBeTruthy()
    expect(descendants(navs[0]).map((n) => n.tag)).not.toContain("RailProjects")
  })

  it("offers collapse in the full rail and expand in the strip, and hides the resize handle when collapsed", () => {
    const testIds = (node) =>
      descendants(node).map((n) => n.props.find((p) => p.name === "data-test")?.value?.content)
    expect(testIds(navs[1])).toContain("rail-collapse")
    expect(testIds(navs[0])).toContain("rail-expand")
    const handle = elements(elements(root)[0]).find((n) => classes(n).includes("cursor-col-resize"))
    expect(directive(handle, "if")?.exp.content).toBe("collapsible && !isCollapsed")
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
      props: { collapsible: false },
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

  it("ignores an unknown stored view and falls back to Projects", () => {
    localStorage.setItem(VIEW_KEY, "nonsense")
    _resetRailViewForTests()
    const wrapper = mountPane()
    expect(wrapper.find("rail-projects-stub").exists()).toBe(true)
    wrapper.unmount()
  })
})

describe("RailPane in the phone drawer", () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.setItem("kt.rail.collapsed", "1")
  })
  afterEach(() => localStorage.removeItem("kt.rail.collapsed"))

  const render = (props) =>
    shallowMount(RailPane, { props, global: { stubs: { BrandMark: true } } })

  it("collapses to the icon strip in the shell when the pref says so", () => {
    const wrapper = render({})
    expect(wrapper.find("[data-test='rail-collapsed']").exists()).toBe(true)
  })

  it("ignores the collapsed pref, hides collapse and resize, and fills the drawer", () => {
    const wrapper = render({ collapsible: false })
    expect(wrapper.find("[data-test='rail-collapsed']").exists()).toBe(false)
    expect(wrapper.find("[data-test='rail-collapse']").exists()).toBe(false)
    expect(wrapper.find(".cursor-col-resize").exists()).toBe(false)
    expect(wrapper.classes()).toContain("w-full")
    expect(wrapper.attributes("style") || "").not.toContain("width")
  })
})

describe("RailPane in the phone drawer", () => {
  afterEach(() => setAppMode("terrarium"))

  it("offers no Studio, which the compact shell cannot show", () => {
    setActivePinia(createPinia())
    const drawer = shallowMount(RailPane, { props: { collapsible: false } })
    expect(drawer.findComponent({ name: "RailAppSwitch" }).exists()).toBe(false)
    const desktop = shallowMount(RailPane)
    expect(desktop.findComponent({ name: "RailAppSwitch" }).exists()).toBe(true)
  })

  it("shows the Terrarium navigation when Studio was last open in this browser", () => {
    setActivePinia(createPinia())
    setAppMode("studio")
    const drawer = shallowMount(RailPane, { props: { collapsible: false } })
    expect(drawer.findComponent({ name: "RailNav" }).exists()).toBe(true)
  })
})
