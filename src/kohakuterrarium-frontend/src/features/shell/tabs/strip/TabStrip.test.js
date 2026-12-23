import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { h } from "vue"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import TabStrip from "@/features/shell/tabs/strip/TabStrip.vue"
import TabDragAvatar from "@/features/shell/tabs/strip/TabDragAvatar.vue"
import InlineName from "@/design/InlineName.vue"
import {
  _registeredStripIds,
  _resetForTests,
  useSplitDrag,
} from "@/features/shell/tabs/strip/useSplitDrag"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

const Host = {
  props: { groupId: { type: String, default: null } },
  setup(props) {
    return () => h("div", [h(TabStrip, { groupId: props.groupId }), h(TabDragAvatar)])
  },
}

const ROW = { top: 0, bottom: 32, height: 32, y: 16 }

function pointerEvent(type, x, y, extra = {}) {
  const event = new MouseEvent(type, {
    bubbles: true,
    cancelable: true,
    clientX: x,
    clientY: y,
    button: 0,
    buttons: 1,
    ...extra,
  })
  Object.defineProperty(event, "pointerId", { value: 1 })
  Object.defineProperty(event, "pointerType", { value: "mouse" })
  return event
}

function move(x, y, extra) {
  window.dispatchEvent(pointerEvent("pointermove", x, y, extra))
}

function up(x, y, extra) {
  window.dispatchEvent(pointerEvent("pointerup", x, y, extra))
}

function stubLayout(el, left) {
  Object.defineProperty(el, "offsetLeft", { value: left, configurable: true })
  Object.defineProperty(el, "offsetWidth", { value: 100, configurable: true })
  el.setPointerCapture = vi.fn()
  el.releasePointerCapture = vi.fn()
  el.hasPointerCapture = vi.fn(() => false)
  el.getBoundingClientRect = () => {
    const moved = /translateX\((-?[\d.]+)px\)/.exec(el.style.transform)
    const dx = moved ? Number(moved[1]) : 0
    return { ...ROW, left: left + dx, right: left + dx + 100, width: 100, x: left + dx }
  }
}

function stubStripRect(strip, left = 100, top = 5) {
  strip.getBoundingClientRect = () => ({
    left,
    right: left + 300,
    top,
    height: 32,
    width: 300,
    x: left,
    y: top,
    bottom: top + 32,
  })
}

let tabs
let wrapper
let tabsEls
let frames
let point

function flushFrame() {
  const run = frames
  frames = []
  for (const callback of run) callback()
}

const avatar = () => document.querySelector('[data-test="tab-drag-avatar"]')
const stripEl = () => wrapper.element.querySelector(".overflow-x-auto")
const styleOf = (id) => wrapper.element.querySelector(`[data-tab-id="${id}"]`).style
const order = () => [...tabs.tabGroups[tabs.focusedGroupId].tabIds]
const grabbing = () => document.documentElement.classList.contains("kt-tab-dragging")

function pressTab(index, x = 10, y = 16) {
  tabsEls[index].dispatchEvent(pointerEvent("pointerdown", x, y))
}

function restub() {
  tabsEls = [...wrapper.element.querySelectorAll("[data-tab-id]")]
  tabsEls.forEach((el, i) => stubLayout(el, i * 100))
}

beforeEach(() => {
  localStorage.clear()
  _resetForTests()
  document.documentElement.classList.remove("kt-tab-dragging")
  frames = []
  vi.stubGlobal("requestAnimationFrame", (callback) => frames.push(callback))
  vi.stubGlobal("cancelAnimationFrame", () => {})
  point = { el: null }
  const before = document.elementFromPoint
  document.elementFromPoint = (x, y) => (typeof point.el === "function" ? point.el(x, y) : point.el)
  point.restore = () => {
    if (before) document.elementFromPoint = before
    else delete document.elementFromPoint
  }
  setActivePinia(createPinia())
  tabs = useTabsStore()
  tabs.openTab({ kind: "code-editor", id: "code-editor:a", slug: "a" })
  tabs.openTab({ kind: "code-editor", id: "code-editor:b", slug: "b" })
  tabs.openTab({ kind: "code-editor", id: "code-editor:c", slug: "c" })
  wrapper = mount(Host, { props: { groupId: tabs.focusedGroupId } })
  restub()
})

afterEach(() => {
  wrapper?.unmount()
  point?.restore()
  delete window.__TAURI_INTERNALS__
  vi.restoreAllMocks()
})

describe("the tab strip while a tab is dragged with the pointer", () => {
  it("slides the tabs toward the source slot and drops at the pointer's slot", async () => {
    const strip = stripEl()
    point.el = strip
    pressTab(0)
    move(280, 16)
    await wrapper.vm.$nextTick()

    expect(styleOf("code-editor:a").transform).toBe("translateX(200px)")
    expect(styleOf("code-editor:a").visibility).toBe("hidden")
    expect(styleOf("code-editor:b").transform).toBe("translateX(-100px)")
    expect(styleOf("code-editor:c").transform).toBe("translateX(-100px)")

    up(280, 16)
    await wrapper.vm.$nextTick()
    expect(order()).toEqual(["code-editor:b", "code-editor:c", "code-editor:a"])
    expect(styleOf("code-editor:a").transform).toBe("")
    expect(styleOf("code-editor:b").transform).toBe("")
  })

  it("drops a tab on the right half of another tab after it, and the left half before it", async () => {
    point.el = tabsEls[2]
    pressTab(1)
    move(275, 16)
    up(275, 16)
    await wrapper.vm.$nextTick()
    expect(order()).toEqual(["code-editor:a", "code-editor:c", "code-editor:b"])

    restub()
    point.el = tabsEls[0]
    pressTab(1)
    move(40, 16)
    up(40, 16)
    await wrapper.vm.$nextTick()
    expect(order()).toEqual(["code-editor:c", "code-editor:a", "code-editor:b"])
  })

  it("treats a move of less than 4px as a click and starts nothing", async () => {
    point.el = stripEl()
    pressTab(1)
    move(12, 16)
    expect(useSplitDrag().dragging.value).toBe(null)
    expect(grabbing()).toBe(false)
    up(12, 16)
    await wrapper.vm.$nextTick()
    tabsEls[1].dispatchEvent(new MouseEvent("click", { bubbles: true }))
    expect(tabs.tabGroups[tabs.focusedGroupId].activeId).toBe("code-editor:b")
    expect(order()).toEqual(["code-editor:a", "code-editor:b", "code-editor:c"])
  })

  it("marks the page as grabbing and captures the pointer while dragging, then releases both", async () => {
    point.el = stripEl()
    pressTab(0)
    move(20, 16)
    await wrapper.vm.$nextTick()
    expect(grabbing()).toBe(true)
    expect(tabsEls[0].setPointerCapture).toHaveBeenCalledWith(1)
    expect(avatar()).not.toBe(null)

    up(20, 16)
    await wrapper.vm.$nextTick()
    expect(grabbing()).toBe(false)
    expect(tabsEls[0].releasePointerCapture).toHaveBeenCalledWith(1)
    expect(avatar()).toBe(null)

    tabs.activateTab("code-editor:b")
    tabsEls[0].dispatchEvent(new MouseEvent("click", { bubbles: true }))
    expect(tabs.tabGroups[tabs.focusedGroupId].activeId).toBe("code-editor:b")
    expect(useSplitDrag().consumeClick()).toBe(false)
  })

  it("hides the dragged tab, closes its gap after it leaves the strip and reopens it on return", async () => {
    const strip = stripEl()
    point.el = strip
    pressTab(0)
    move(160, 16)
    await wrapper.vm.$nextTick()
    expect(styleOf("code-editor:a").visibility).toBe("hidden")
    expect(styleOf("code-editor:a").transform).toBe("translateX(100px)")
    expect(styleOf("code-editor:b").transform).toBe("translateX(-100px)")
    expect(styleOf("code-editor:c").transform).toBe("")

    point.el = document.body
    move(160, 300)
    await wrapper.vm.$nextTick()
    expect(styleOf("code-editor:a").visibility).toBe("hidden")
    expect(styleOf("code-editor:a").transform).toBe("")
    expect(styleOf("code-editor:b").transform).toBe("translateX(-100px)")
    expect(styleOf("code-editor:c").transform).toBe("translateX(-100px)")

    point.el = strip
    move(160, 16)
    await wrapper.vm.$nextTick()
    expect(styleOf("code-editor:b").transform).toBe("translateX(-100px)")
    expect(styleOf("code-editor:c").transform).toBe("")
    expect(styleOf("code-editor:a").transform).toBe("translateX(100px)")
    up(160, 16)
  })

  it("does not start a drag while the tab's name is being edited", async () => {
    tabs.openTab({ kind: "attach", id: "attach:graph-9", target: "graph-9" })
    await wrapper.vm.$nextTick()
    restub()
    wrapper.findComponent(InlineName).vm.$emit("editing", true)
    await wrapper.vm.$nextTick()
    point.el = stripEl()
    pressTab(3)
    move(10, 16)
    move(300, 16)
    expect(useSplitDrag().dragging.value).toBe(null)
    expect(grabbing()).toBe(false)
    expect(styleOf("attach:graph-9").visibility).toBe("")
    up(300, 16)
  })

  it("drops without a transition and brings it back after two frames", async () => {
    const strip = stripEl()
    point.el = strip
    pressTab(0)
    move(280, 16)
    await wrapper.vm.$nextTick()
    expect(styleOf("code-editor:b").transition).toBe("transform 150ms")

    up(280, 16)
    await wrapper.vm.$nextTick()
    expect(styleOf("code-editor:b").transform).toBe("")
    expect(styleOf("code-editor:b").transition).toBe("")
    expect(styleOf("code-editor:a").transition).toBe("")

    flushFrame()
    await wrapper.vm.$nextTick()
    expect(styleOf("code-editor:b").transition).toBe("")
    flushFrame()
    await wrapper.vm.$nextTick()
    expect(styleOf("code-editor:b").transition).toBe("transform 150ms")
  })

  it("keeps the transition when the pointer leaves the strip", async () => {
    point.el = stripEl()
    pressTab(0)
    move(280, 16)
    await wrapper.vm.$nextTick()
    point.el = document.body
    move(280, 300)
    await wrapper.vm.$nextTick()
    expect(styleOf("code-editor:b").transform).toBe("translateX(-100px)")
    expect(styleOf("code-editor:b").transition).toBe("transform 150ms")
    up(280, 300)
  })

  it("shows the avatar snapped to the strip row and removes it on drop", async () => {
    const strip = stripEl()
    stubStripRect(strip)
    point.el = (x, y) => (y < 40 ? strip : document.body)
    pressTab(0, 10, 16)
    move(300, 200)
    await wrapper.vm.$nextTick()
    expect(avatar()).not.toBe(null)
    expect(avatar().style.left).toBe("290px")
    expect(avatar().style.top).toBe("184px")

    move(300, 10)
    await wrapper.vm.$nextTick()
    expect(avatar().style.left).toBe("290px")
    expect(avatar().style.top).toBe("5px")

    up(300, 10)
    await wrapper.vm.$nextTick()
    expect(avatar()).toBe(null)
  })
})

describe("a scrolled tab strip", () => {
  it("keeps the insertion slot right after the strip scrolls during the drag", async () => {
    const strip = stripEl()
    stubStripRect(strip)
    point.el = strip
    pressTab(0)
    move(380, 16)
    await wrapper.vm.$nextTick()
    expect(styleOf("code-editor:b").transform).toBe("translateX(-100px)")
    expect(styleOf("code-editor:c").transform).toBe("translateX(-100px)")

    strip.scrollLeft = 150
    move(130, 16)
    await wrapper.vm.$nextTick()
    expect(styleOf("code-editor:a").transform).toBe("translateX(100px)")
    expect(styleOf("code-editor:b").transform).toBe("translateX(-100px)")
    expect(styleOf("code-editor:c").transform).toBe("")
    up(130, 16)
  })
})

describe("a session window dragged over the main window", () => {
  let invoke
  const ghostCalls = () => invoke.mock.calls.filter(([name]) => name === "popout_ghost")

  beforeEach(() => {
    invoke = vi.fn(async () => true)
    window.__TAURI_INTERNALS__ = { invoke }
  })

  function hover(x, y = 10, scope = "graph-9") {
    useSplitDrag().onPopoutHover({ scope, x, y })
  }

  function release(x, y = 10, scope = "graph-9") {
    useSplitDrag().onPopoutRelease({ scope, x, y })
  }

  it("exposes its group on the strip and opens a gap while the window hovers it", async () => {
    expect(wrapper.element.querySelector("[data-tab-strip]").getAttribute("data-tab-strip")).toBe(
      tabs.focusedGroupId,
    )
    point.el = tabsEls[0]

    hover(120)
    await wrapper.vm.$nextTick()
    expect(styleOf("code-editor:a").transform).toBe("")
    expect(styleOf("code-editor:b").transform).toBe("translateX(120px)")
    expect(styleOf("code-editor:c").transform).toBe("translateX(120px)")
    expect(ghostCalls()).toEqual([["popout_ghost", { args: ["graph-9", true] }]])

    hover(250)
    await wrapper.vm.$nextTick()
    expect(styleOf("code-editor:c").transform).toBe("translateX(120px)")
    expect(styleOf("code-editor:b").transform).toBe("")
    expect(ghostCalls()).toHaveLength(1)

    hover(null, null)
    await wrapper.vm.$nextTick()
    expect(styleOf("code-editor:c").transform).toBe("")
    expect(ghostCalls()).toEqual([
      ["popout_ghost", { args: ["graph-9", true] }],
      ["popout_ghost", { args: ["graph-9", false] }],
    ])
  })

  it("places the session at the slot on release, activates it and docks the window", async () => {
    point.el = tabsEls[0]
    hover(120)
    await wrapper.vm.$nextTick()
    release(120)
    await wrapper.vm.$nextTick()
    expect(order()).toEqual(["code-editor:a", "attach:graph-9", "code-editor:b", "code-editor:c"])
    expect(tabs.tabGroups[tabs.focusedGroupId].activeId).toBe("attach:graph-9")
    expect(useSplitDrag().settling.value).toBe(true)
    expect(styleOf("code-editor:b").transform).toBe("")
    const calls = invoke.mock.calls.map(([name, payload]) => [name, payload.args])
    expect(calls).toContainEqual(["popout_ghost", ["graph-9", false]])
    expect(calls).toContainEqual(["popout_dock", ["graph-9"]])
  })

  it("places an existing tab of the session at a non-zero slot without shifting it by one", async () => {
    tabs.openTab({ kind: "attach", id: "attach:graph-9", target: "graph-9" })
    tabs.moveTabToGroup(tabs.focusedGroupId, "attach:graph-9", tabs.focusedGroupId, 1)
    tabs.activateTab("code-editor:a")
    await wrapper.vm.$nextTick()
    restub()
    point.el = tabsEls[0]

    hover(310)
    await wrapper.vm.$nextTick()
    expect(styleOf("attach:graph-9").transform).toBe("translateX(100px)")
    expect(styleOf("code-editor:b").transform).toBe("translateX(-100px)")
    expect(styleOf("code-editor:c").transform).toBe("")

    release(310)
    await wrapper.vm.$nextTick()
    expect(order()).toEqual(["code-editor:a", "code-editor:b", "attach:graph-9", "code-editor:c"])
    expect(tabs.tabGroups[tabs.focusedGroupId].activeId).toBe("attach:graph-9")
  })

  it("leaves the tabs alone when the window is released outside the strip", async () => {
    point.el = document.body
    hover(120)
    await wrapper.vm.$nextTick()
    expect(styleOf("code-editor:b").transform).toBe("")
    release(120)
    await wrapper.vm.$nextTick()
    expect(order()).toEqual(["code-editor:a", "code-editor:b", "code-editor:c"])
    expect(invoke).not.toHaveBeenCalledWith("popout_dock", expect.anything())
  })
})

describe("the strip's registration follows its group id", () => {
  beforeEach(() => {
    point.el = stripEl()
  })

  it("re-registers the strip when its group id changes", async () => {
    const g1 = tabs.focusedGroupId
    const g2 = tabs.splitTabGroup(g1, "horizontal", "after", "code-editor:c")
    tabs.moveTabToGroup(g1, "code-editor:b", g2, -1)
    await wrapper.vm.$nextTick()
    await wrapper.setProps({ groupId: g2 })
    await wrapper.vm.$nextTick()
    restub()
    expect(tabs.tabGroups[g2].tabIds).toEqual(["code-editor:c", "code-editor:b"])
    expect(_registeredStripIds()).toEqual([g2])

    point.el = stripEl()
    pressTab(0)
    move(180, 16)
    expect(useSplitDrag().stripHover.value).toMatchObject({ groupId: g2, index: 1 })
    up(180, 16)
    await wrapper.vm.$nextTick()
    expect(tabs.tabGroups[g2].tabIds).toEqual(["code-editor:b", "code-editor:c"])

    wrapper.unmount()
    wrapper = null
    expect(_registeredStripIds()).toEqual([])
  })

  it("still reorders after closeAll replaces the group", async () => {
    const old = tabs.focusedGroupId
    tabs.closeAll()
    tabs.openTab({ kind: "code-editor", id: "code-editor:a", slug: "a" })
    tabs.openTab({ kind: "code-editor", id: "code-editor:b", slug: "b" })
    const next = tabs.focusedGroupId
    expect(next).not.toBe(old)
    expect(tabs.tabGroups[next].tabIds).toEqual(["dashboard", "code-editor:a", "code-editor:b"])
    await wrapper.setProps({ groupId: next })
    await wrapper.vm.$nextTick()
    restub()
    expect(_registeredStripIds()).toEqual([next])

    point.el = stripEl()
    pressTab(0)
    move(160, 16)
    expect(useSplitDrag().stripHover.value).toMatchObject({ groupId: next, index: 1 })
    up(160, 16)
    await wrapper.vm.$nextTick()
    expect(tabs.tabGroups[next].tabIds).toEqual(["code-editor:a", "dashboard", "code-editor:b"])
  })

  it("still reorders after hydration moves the single leaf to another id", async () => {
    const orig = tabs.focusedGroupId
    const snapshot = tabs.serializeToStorage()
    const renamed = {
      ...snapshot,
      tabGroups: {
        tg_77: { tabIds: [...snapshot.tabGroups[orig].tabIds], activeId: snapshot.activeId },
      },
      tabTree: { type: "leaf", id: "tg_77" },
      focusedGroupId: "tg_77",
      activeId: snapshot.activeId,
    }
    tabs.loadFromStorage(renamed)
    await wrapper.vm.$nextTick()
    await wrapper.setProps({ groupId: "tg_77" })
    await wrapper.vm.$nextTick()
    restub()
    expect(_registeredStripIds()).toEqual(["tg_77"])

    point.el = stripEl()
    pressTab(0)
    move(280, 16)
    expect(useSplitDrag().stripHover.value).toMatchObject({ groupId: "tg_77", index: 2 })
    up(280, 16)
    await wrapper.vm.$nextTick()
    expect(tabs.tabGroups.tg_77.tabIds).toEqual(["code-editor:b", "code-editor:c", "code-editor:a"])
  })

  it("a textarea blur after pointerdown does not stop the drag and its drop", async () => {
    const area = document.createElement("textarea")
    document.body.append(area)
    area.focus()
    point.el = stripEl()

    pressTab(0)
    area.blur()
    move(280, 16)
    await wrapper.vm.$nextTick()
    expect(grabbing()).toBe(true)
    expect(useSplitDrag().dragging.value).toEqual({
      srcGroupId: tabs.focusedGroupId,
      tab: "code-editor:a",
    })
    up(280, 16)
    await wrapper.vm.$nextTick()
    expect(order()).toEqual(["code-editor:b", "code-editor:c", "code-editor:a"])
    area.remove()
  })
})
