import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import TabGroup from "@/features/shell/tabs/strip/TabGroup.vue"
import TabGroupContainer from "@/features/shell/tabs/strip/TabGroupContainer.vue"
import { _resetForTests, useSplitDrag } from "@/features/shell/tabs/strip/useSplitDrag"
import { useTabsStore } from "@/state/tabs/tabs"

const BODY = { left: 0, top: 32, width: 1000, height: 600 }

function pointerEvent(type, x, y) {
  const event = new MouseEvent(type, {
    bubbles: true,
    cancelable: true,
    clientX: x,
    clientY: y,
    button: 0,
    buttons: 1,
  })
  Object.defineProperty(event, "pointerId", { value: 1 })
  Object.defineProperty(event, "pointerType", { value: "mouse" })
  return event
}

function move(x, y) {
  window.dispatchEvent(pointerEvent("pointermove", x, y))
}

function up(x, y) {
  window.dispatchEvent(pointerEvent("pointerup", x, y))
}

const MessageBox = { template: "<textarea />" }

let tabs
let wrapper
let content
let restorePoint

function stubTab(el) {
  el.getBoundingClientRect = () => ({
    left: 0,
    top: 0,
    width: 100,
    height: 32,
    right: 100,
    bottom: 32,
  })
  el.setPointerCapture = vi.fn()
  el.releasePointerCapture = vi.fn()
  el.hasPointerCapture = vi.fn(() => false)
}

beforeEach(() => {
  localStorage.clear()
  _resetForTests()
  document.documentElement.classList.remove("kt-tab-dragging")
  vi.stubGlobal("requestAnimationFrame", () => 1)
  vi.stubGlobal("cancelAnimationFrame", () => {})
  setActivePinia(createPinia())
  tabs = useTabsStore()
  tabs.openTab({ kind: "code-editor", id: "code-editor:a", slug: "a" })
  tabs.openTab({ kind: "code-editor", id: "code-editor:b", slug: "b" })
  wrapper = mount(TabGroup, {
    props: { groupId: tabs.focusedGroupId },
    global: { stubs: { TabContent: MessageBox } },
  })
  content = wrapper.element.querySelector("[data-tab-group-content]")
  content.getBoundingClientRect = () => BODY
  const before = document.elementFromPoint
  document.elementFromPoint = () => content
  restorePoint = () => {
    if (before) document.elementFromPoint = before
    else delete document.elementFromPoint
  }
})

afterEach(() => {
  wrapper?.unmount()
  restorePoint?.()
  _resetForTests()
  document.documentElement.classList.remove("kt-tab-dragging")
})

describe("a tab dragged over its group's content", () => {
  it("shows the edge tint and clears it on Escape", async () => {
    const tab = wrapper.find('[data-tab-id="code-editor:a"]').element
    stubTab(tab)
    const tint = () => wrapper.find(".bg-iolite\\/25").exists()
    const selects = () =>
      document.body.dispatchEvent(new Event("selectstart", { bubbles: true, cancelable: true }))

    tab.dispatchEvent(pointerEvent("pointerdown", 10, 10))
    expect(selects()).toBe(false)
    move(30, 10)
    move(950, 300)
    await wrapper.vm.$nextTick()
    expect(tint()).toBe(true)
    expect(useSplitDrag().hoverEdge.value).toEqual({ groupId: tabs.focusedGroupId, edge: "right" })

    window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))
    await wrapper.vm.$nextTick()
    expect(tint()).toBe(false)
    expect(useSplitDrag().dragging.value).toBe(null)
    expect(document.documentElement.classList.contains("kt-tab-dragging")).toBe(false)
    expect(selects()).toBe(true)
  })

  it("clears the tint after the drop and splits the group at the edge", async () => {
    const tab = wrapper.find('[data-tab-id="code-editor:a"]').element
    stubTab(tab)
    const tint = () => wrapper.find(".bg-iolite\\/25").exists()

    tab.dispatchEvent(pointerEvent("pointerdown", 10, 10))
    move(30, 10)
    move(950, 300)
    await wrapper.vm.$nextTick()
    expect(tint()).toBe(true)

    up(950, 300)
    await wrapper.vm.$nextTick()
    expect(tint()).toBe(false)
    expect(tabs.groupCount).toBe(2)
    const groups = Object.values(tabs.tabGroups).map((g) => g.tabIds)
    expect(groups).toContainEqual(["code-editor:b"])
    expect(groups).toContainEqual(["code-editor:a"])
  })

  it("moves the tab into another group dropped at its center", async () => {
    const tab = wrapper.find('[data-tab-id="code-editor:a"]').element
    stubTab(tab)
    const other = tabs.splitTabGroup(tabs.focusedGroupId, "horizontal", "after", "code-editor:b")
    await wrapper.vm.$nextTick()
    const otherContent = document.createElement("div")
    otherContent.setAttribute("data-tab-group-content", other)
    otherContent.getBoundingClientRect = () => BODY
    document.body.append(otherContent)
    document.elementFromPoint = () => otherContent

    tab.dispatchEvent(pointerEvent("pointerdown", 10, 10))
    move(30, 10)
    move(500, 300)
    up(500, 300)
    await wrapper.vm.$nextTick()
    expect(tabs.tabGroups[other].tabIds).toEqual(["code-editor:b", "code-editor:a"])
    otherContent.remove()
  })
})

describe("tab group identity while tabs move", () => {
  it("keeps the group components when tabs reorder and move between groups", async () => {
    tabs.openTab({ kind: "code-editor", id: "code-editor:a", slug: "a" })
    tabs.openTab({ kind: "code-editor", id: "code-editor:b", slug: "b" })
    tabs.openTab({ kind: "code-editor", id: "code-editor:c", slug: "c" })
    const existing = tabs.focusedGroupId
    const container = mount(TabGroupContainer, {
      global: { stubs: { TabContent: MessageBox } },
    })
    await container.vm.$nextTick()
    const uids = () =>
      Object.fromEntries(
        container.findAllComponents(TabGroup).map((c) => [c.props("groupId"), c.vm.$.uid]),
      )
    const first = uids()
    expect(Object.keys(first)).toEqual([existing])

    tabs.moveTabToGroup(existing, "code-editor:a", existing, 1)
    await container.vm.$nextTick()
    expect(uids()).toEqual(first)

    const second = tabs.splitTabGroup(existing, "horizontal", "after", "code-editor:c")
    await container.vm.$nextTick()
    const split = uids()
    expect(Object.keys(split).sort()).toEqual([existing, second].sort())

    tabs.moveTabToGroup(existing, "code-editor:b", second, -1)
    await container.vm.$nextTick()
    expect(uids()).toEqual(split)
    container.unmount()
  })
})
