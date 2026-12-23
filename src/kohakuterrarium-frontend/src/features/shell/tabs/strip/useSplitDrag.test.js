/**
 * ``useSplitDrag`` — macro tab-group drag state machine. Drives the
 * real ``tabs`` store so the asserts observe actual move/split effects.
 * Module-scoped drag state is reset via ``_resetForTests`` per case.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"

import { useSplitDrag, _registeredStripIds, _resetForTests } from "./useSplitDrag.js"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

const defaultElementFromPoint = document.elementFromPoint
let frames = []
function flushFrame() {
  const run = frames
  frames = []
  for (const callback of run) callback()
}

function fakePointAt(el) {
  const before = document.elementFromPoint
  document.elementFromPoint = () => el
  return () => {
    if (before) document.elementFromPoint = before
    else delete document.elementFromPoint
  }
}

function tabElement(rect = { left: 0, top: 0, width: 100, height: 32 }) {
  const el = document.createElement("div")
  const listeners = new Map()
  el.captured = []
  el.released = []
  el.listeners = listeners
  el.getBoundingClientRect = () => rect
  el.setPointerCapture = (id) => el.captured.push(id)
  el.releasePointerCapture = (id) => el.released.push(id)
  el.hasPointerCapture = () => false
  el.addEventListener = (type, fn) => listeners.set(type, fn)
  el.removeEventListener = (type) => listeners.delete(type)
  return el
}

function down(el, x, y, extra = {}) {
  const event = {
    button: 0,
    pointerId: 1,
    pointerType: "mouse",
    clientX: x,
    clientY: y,
    target: el,
    currentTarget: el,
    ...extra,
  }
  return event
}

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
  return event
}

function move(x, y, extra) {
  window.dispatchEvent(pointerEvent("pointermove", x, y, extra))
}

function up(x, y, extra) {
  window.dispatchEvent(pointerEvent("pointerup", x, y, extra))
}

const grabbing = () => document.documentElement.classList.contains("kt-tab-dragging")
const tick = () => new Promise((resolve) => setTimeout(resolve, 0))

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  _resetForTests()
  frames = []
  vi.stubGlobal("requestAnimationFrame", (callback) => frames.push(callback))
  vi.stubGlobal("cancelAnimationFrame", () => {})
  document.elementFromPoint = () => null
})
afterEach(() => {
  _resetForTests()
  document.documentElement.classList.remove("kt-tab-dragging")
  document.body.innerHTML = ""
  vi.unstubAllGlobals()
  delete window.__TAURI_INTERNALS__
  if (defaultElementFromPoint) document.elementFromPoint = defaultElementFromPoint
  else delete document.elementFromPoint
})

/** Seed two groups: g1=[dashboard, a], g2=[b]. Returns ids. */
function seedTwoGroups() {
  const tabs = useTabsStore()
  tabs.openTab({ kind: "dashboard", id: "dashboard" })
  tabs.openTab({ kind: "code-editor", id: "code-editor:a", slug: "a" })
  tabs.openTab({ kind: "code-editor", id: "code-editor:b", slug: "b" })
  const g1 = tabs.focusedGroupId
  const g2 = tabs.splitTabGroup(g1, "horizontal", "after", "code-editor:b", g1)
  return { tabs, g1, g2 }
}

const ITEMS = [
  { id: "dashboard", left: 0, width: 90 },
  { id: "code-editor:a", left: 90, width: 100 },
  { id: "code-editor:b", left: 190, width: 100 },
]
const ROW = { left: 0, right: 300, top: 0, height: 32, scrollLeft: 0 }

function stripOver(groupId) {
  const el = document.createElement("div")
  el.dataset.tabStrip = groupId
  document.body.append(el)
  return el
}

function contentOver(groupId, rect = { left: 0, top: 0, width: 400, height: 300 }) {
  const el = document.createElement("div")
  el.dataset.tabGroupContent = groupId
  el.getBoundingClientRect = () => rect
  document.body.append(el)
  return el
}

/** Start a drag of `tab` from `groupId`: pointerdown then a move past the 4px threshold. */
function startDrag(drag, el, groupId, tab, info = null) {
  drag.onTabPointerDown(down(el, 10, 10), groupId, tab, info ?? { title: tab })
  move(20, 10)
}

describe("useSplitDrag — drag start", () => {
  it("starts only after 4px, marks the page as grabbing and writes no drag payload", () => {
    const { g1 } = seedTwoGroups()
    const drag = useSplitDrag()
    const el = tabElement()
    const press = down(el, 10, 10)
    press.dataTransfer = { setData: vi.fn(), getData: vi.fn(() => "") }
    drag.onTabPointerDown(press, g1, "code-editor:a", { title: "a" })
    move(12, 11)
    expect(drag.dragging.value).toBe(null)
    expect(grabbing()).toBe(false)

    move(20, 10)
    expect(drag.dragging.value).toEqual({ srcGroupId: g1, tab: "code-editor:a" })
    expect(grabbing()).toBe(true)
    expect(el.captured).toEqual([1])
    expect(drag.avatar.value).toMatchObject({
      id: "code-editor:a",
      width: 100,
      height: 32,
      grabX: 10,
      grabY: 10,
    })
    expect(press.dataTransfer.setData).not.toHaveBeenCalled()
  })

  it("treats a short move as a click and leaves nothing behind", () => {
    const { g1 } = seedTwoGroups()
    const drag = useSplitDrag()
    const el = tabElement()
    drag.onTabPointerDown(down(el, 10, 10), g1, "code-editor:a", { title: "a" })
    move(12, 11)
    up(12, 11)
    expect(drag.dragging.value).toBe(null)
    expect(drag.avatar.value).toBe(null)
    expect(grabbing()).toBe(false)
    expect(el.captured).toEqual([])
    expect(drag.consumeClick()).toBe(false)
  })

  it("ignores the other mouse buttons and buttons inside the tab", () => {
    const { g1 } = seedTwoGroups()
    const drag = useSplitDrag()
    const el = tabElement()
    drag.onTabPointerDown(down(el, 10, 10, { button: 2 }), g1, "code-editor:a", { title: "a" })
    move(40, 10)
    expect(drag.dragging.value).toBe(null)
    up(40, 10)

    const button = { closest: (sel) => (sel === "button" ? {} : null) }
    drag.onTabPointerDown(down(el, 10, 10, { target: button }), g1, "code-editor:a", { title: "a" })
    move(40, 10)
    expect(drag.dragging.value).toBe(null)
    up(40, 10)
  })
})

describe("useSplitDrag — pointer drag inside the window", () => {
  it("moves a tab into another group dropped at the content center", async () => {
    const { tabs, g1, g2 } = seedTwoGroups()
    const drag = useSplitDrag()
    const el = tabElement()
    const restore = fakePointAt(contentOver(g2))

    startDrag(drag, el, g1, "code-editor:a")
    move(200, 150)
    expect(drag.hoverEdge.value).toEqual({ groupId: g2, edge: "center" })
    up(200, 150)
    await Promise.resolve()
    expect(tabs.tabGroups[g2].tabIds).toEqual(["code-editor:b", "code-editor:a"])
    expect(tabs.tabGroups[g1].tabIds).toEqual(["dashboard"])
    expect(tabs.focusedGroupId).toBe(g2)
    expect(drag.dragging.value).toBe(null)
    expect(grabbing()).toBe(false)
    expect(drag.consumeClick()).toBe(true)
    restore()
  })

  it("splits the target group at an edge drop", () => {
    const { tabs, g1, g2 } = seedTwoGroups()
    const drag = useSplitDrag()
    const el = tabElement()
    const restore = fakePointAt(contentOver(g2))

    startDrag(drag, el, g1, "code-editor:a")
    move(395, 150)
    expect(drag.hoverEdge.value).toEqual({ groupId: g2, edge: "right" })
    up(395, 150)
    expect(tabs.groupCount).toBe(3)
    expect(tabs.tabGroups[g1].tabIds).toEqual(["dashboard"])
    restore()
  })

  it("reorders inside its own strip at the pointer's slot", () => {
    const { tabs, g1 } = seedTwoGroups()
    const drag = useSplitDrag()
    const el = tabElement()
    drag.registerStrip(
      g1,
      () => ITEMS,
      () => ROW,
    )
    const restore = fakePointAt(stripOver(g1))

    startDrag(drag, el, g1, "code-editor:a")
    move(250, 10)
    expect(drag.stripHover.value).toMatchObject({
      groupId: g1,
      draggedId: "code-editor:a",
      index: 2,
    })
    up(250, 10)
    expect(tabs.tabGroups[g1].tabIds).toEqual(["dashboard", "code-editor:a"])
    restore()
  })

  it("keeps the slot right after the strip scrolls during the drag", () => {
    const { g1 } = seedTwoGroups()
    const drag = useSplitDrag()
    const el = tabElement()
    const row = { left: 100, right: 400, top: 5, height: 32, scrollLeft: 0 }
    drag.registerStrip(
      g1,
      () => ITEMS,
      () => row,
    )
    const restore = fakePointAt(stripOver(g1))

    startDrag(drag, el, g1, "code-editor:a")
    move(480, 10)
    expect(drag.stripHover.value.index).toBe(2)
    row.scrollLeft = 150
    move(230, 10)
    // 230 - 100 + 150 = 280 in content coordinates: past a (140) and b (240).
    expect(drag.stripHover.value.index).toBe(2)
    move(150, 10)
    // 150 - 100 + 150 = 200: past a (140) only.
    expect(drag.stripHover.value.index).toBe(1)
    up(150, 10)
    restore()
  })

  it("clears the hover state when the pointer leaves strips and content", () => {
    const { g1, g2 } = seedTwoGroups()
    const drag = useSplitDrag()
    const el = tabElement()
    const restore = fakePointAt(contentOver(g2))
    startDrag(drag, el, g1, "code-editor:a")
    move(200, 150)
    expect(drag.hoverEdge.value).not.toBe(null)
    restore()
    const restoreBody = fakePointAt(document.body)
    move(200, 500)
    expect(drag.hoverEdge.value).toBe(null)
    expect(drag.stripHover.value).toBe(null)
    up(200, 500)
    expect(useTabsStore().tabGroups[g1].tabIds).toEqual(["dashboard", "code-editor:a"])
    restoreBody()
  })

  it("measures the strip again when the pointer comes back from the content", () => {
    const { g1, g2 } = seedTwoGroups()
    const drag = useSplitDrag()
    const el = tabElement()
    const first = vi.fn(() => ITEMS)
    drag.registerStrip(g1, first, () => ROW)
    const content = contentOver(g2)
    const restore = fakePointAt(stripOver(g1))

    startDrag(drag, el, g1, "code-editor:a")
    move(200, 10)
    move(220, 10)
    expect(first).toHaveBeenCalledTimes(1)

    restore()
    const restoreContent = fakePointAt(content)
    move(200, 150)
    expect(drag.stripHover.value).toBe(null)

    restoreContent()
    const restoreStrip = fakePointAt(stripOver(g1))
    move(200, 10)
    expect(first).toHaveBeenCalledTimes(2)
    up(200, 10)
    restoreStrip()
  })
})

describe("useSplitDrag — cancelling a pointer drag", () => {
  function cancelWith(action, released = [1]) {
    setActivePinia(createPinia())
    const { tabs, g1, g2 } = seedTwoGroups()
    const drag = useSplitDrag()
    const el = tabElement()
    const restore = fakePointAt(contentOver(g2))
    startDrag(drag, el, g1, "code-editor:a")
    move(395, 150)
    expect(drag.hoverEdge.value).not.toBe(null)
    expect(grabbing()).toBe(true)

    action(drag, el)
    expect(drag.dragging.value).toBe(null)
    expect(drag.hoverEdge.value).toBe(null)
    expect(drag.stripHover.value).toBe(null)
    expect(drag.avatar.value).toBe(null)
    expect(grabbing()).toBe(false)
    expect(el.released).toEqual(released)
    expect(tabs.tabGroups[g1].tabIds).toEqual(["dashboard", "code-editor:a"])
    expect(tabs.groupCount).toBe(2)
    restore()
  }

  it("cancels on Escape, pointercancel and a lost pointer capture", () => {
    cancelWith(() =>
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true })),
    )
    cancelWith(() => window.dispatchEvent(pointerEvent("pointercancel", 395, 150)))
    cancelWith((drag, el) => el.listeners.get("lostpointercapture")?.(), [])
  })

  it("removes its window listeners when the drag ends", () => {
    const { g1 } = seedTwoGroups()
    const drag = useSplitDrag()
    const remove = vi.spyOn(window, "removeEventListener")
    const el = tabElement()
    startDrag(drag, el, g1, "code-editor:a")
    up(20, 10)
    const removed = remove.mock.calls.filter((call) => call[2] === true).map((call) => call[0])
    expect(removed).toEqual(
      expect.arrayContaining(["pointermove", "pointerup", "pointercancel", "keydown"]),
    )
    remove.mockRestore()
  })
})

describe("useSplitDrag — dragging a tab out of the window", () => {
  let invoke
  const outside = () => ({ x: window.innerWidth + 40, y: 200 })
  const openCalls = () => invoke.mock.calls.filter(([name]) => name === "open_popout_window")

  beforeEach(() => {
    invoke = vi.fn(async () => true)
    window.__TAURI_INTERNALS__ = { invoke }
  })

  function openAttachTab() {
    const tabs = useTabsStore()
    tabs.activateTab("dashboard")
    tabs.openTab({ kind: "attach", id: "attach:graph-7", target: "graph-7" })
    return tabs
  }

  it("opens the session window at the release point, without a carry point, and closes the tab", async () => {
    const { g1 } = seedTwoGroups()
    const tabs = openAttachTab()
    const drag = useSplitDrag()
    const el = tabElement()
    const restore = fakePointAt(stripOver(g1))
    drag.onTabPointerDown(down(el, 12, 14), g1, "attach:graph-7", {
      title: "Session Seven",
      scope: "graph-7",
    })
    move(30, 14)
    const out = outside()
    move(out.x, out.y)
    await tick()
    expect(openCalls()).toHaveLength(0)
    expect(drag.avatar.value.visible).toBe(false)

    up(out.x, out.y, { screenX: 600, screenY: 300 })
    await tick()
    const open = openCalls()
    expect(open).toHaveLength(1)
    expect(open[0][1].args[0]).toMatchObject({
      scope: "graph-7",
      title: "Session Seven",
      x: 480,
      y: 284,
    })
    expect(open[0][1].args[0]).not.toHaveProperty("carry")
    expect(tabs.byId["attach:graph-7"]).toBeUndefined()
    expect(drag.dragging.value).toBe(null)
    expect(drag.avatar.value).toBe(null)
    expect(grabbing()).toBe(false)
    expect(el.released).toEqual([1])
    restore()
  })

  it("keeps the tab when the session window fails to open", async () => {
    invoke.mockImplementation(async (name) => name === "popout_chip")
    const { g1 } = seedTwoGroups()
    const tabs = openAttachTab()
    const drag = useSplitDrag()
    const el = tabElement()
    const restore = fakePointAt(stripOver(g1))
    drag.onTabPointerDown(down(el, 12, 14), g1, "attach:graph-7", {
      title: "Session Seven",
      scope: "graph-7",
    })
    move(30, 14)
    const out = outside()
    move(out.x, out.y)
    up(out.x, out.y, { screenX: 600, screenY: 300 })
    await tick()
    expect(openCalls()).toHaveLength(1)
    expect(tabs.byId["attach:graph-7"]).toBeTruthy()
    expect(drag.dragging.value).toBe(null)
    restore()
  })

  it("puts a tab that cannot pop out back where it was when released outside", async () => {
    const { g1 } = seedTwoGroups()
    const drag = useSplitDrag()
    const el = tabElement()
    const restore = fakePointAt(stripOver(g1))
    drag.onTabPointerDown(down(el, 10, 10), g1, "code-editor:a", { title: "a", scope: null })
    move(20, 10)
    const out = outside()
    move(out.x, out.y)
    await tick()
    expect(drag.avatar.value.visible).toBe(false)
    up(out.x, out.y)
    expect(openCalls()).toHaveLength(0)
    expect(useTabsStore().tabGroups[g1].tabIds).toEqual(["dashboard", "code-editor:a"])
    restore()
  })
})

describe("useSplitDrag — popout chip", () => {
  let invoke
  const outside = () => ({ x: window.innerWidth + 40, y: 200 })
  const chipSpecs = () =>
    invoke.mock.calls
      .filter(([name]) => name === "popout_chip")
      .map(([, payload]) => payload.args[0])
  const seen = () => chipSpecs().map((spec) => (spec === null ? null : spec.visible))

  beforeEach(() => {
    invoke = vi.fn(async () => true)
    window.__TAURI_INTERNALS__ = { invoke }
  })

  function startAttachDrag() {
    invoke.mockClear()
    setActivePinia(createPinia())
    _resetForTests()
    const { g1 } = seedTwoGroups()
    const tabs = useTabsStore()
    tabs.activateTab("dashboard")
    tabs.openTab({ kind: "attach", id: "attach:graph-7", target: "graph-7" })
    const drag = useSplitDrag()
    const el = tabElement({ left: 10, top: 4, width: 120, height: 32 })
    const restore = fakePointAt(document.body)
    drag.onTabPointerDown(down(el, 30, 12), g1, "attach:graph-7", {
      title: "Seven",
      scope: "graph-7",
    })
    move(40, 12)
    return { drag, el, tabs, restore }
  }

  async function go(x, y) {
    move(x, y)
    await tick()
  }

  it("sends a hidden chip styled from the pressed tab when a session tab drag starts", async () => {
    setActivePinia(createPinia())
    _resetForTests()
    const { g1 } = seedTwoGroups()
    useTabsStore().activateTab("dashboard")
    useTabsStore().openTab({ kind: "attach", id: "attach:graph-7", target: "graph-7" })
    const drag = useSplitDrag()
    const el = tabElement({ left: 10, top: 4, width: 120, height: 32 })
    el.style.background = "rgb(1, 2, 3)"
    el.style.color = "rgb(4, 5, 6)"
    el.style.borderTopWidth = "1px"
    el.style.borderTopStyle = "solid"
    el.style.borderTopColor = "rgb(7, 8, 9)"
    el.style.fontSize = "12px"
    el.style.fontFamily = "Inter"
    const icon = document.createElement("span")
    icon.style.color = "rgb(10, 11, 12)"
    icon.style.setProperty("mask-image", 'url("mask.svg")')
    el.append(icon)
    const restore = fakePointAt(document.body)
    drag.onTabPointerDown(down(el, 30, 12), g1, "attach:graph-7", {
      title: "Seven",
      scope: "graph-7",
    })
    expect(chipSpecs()).toHaveLength(0)

    await go(40, 12)
    expect(chipSpecs()).toHaveLength(1)
    expect(chipSpecs()[0]).toMatchObject({
      visible: false,
      title: "Seven",
      width: 120,
      height: 32,
      grabX: 20,
      grabY: 8,
      style: {
        background: "rgb(1, 2, 3)",
        color: "rgb(4, 5, 6)",
        border: "1px solid rgb(7, 8, 9)",
        font: "12px Inter",
        iconMask: 'url("mask.svg")',
        iconColor: "rgb(10, 11, 12)",
      },
    })
    expect(chipSpecs()[0].style).toHaveProperty("radius")
    restore()
  })

  it("falls back to the page background when the tab background is transparent", async () => {
    document.body.style.backgroundColor = "rgb(240, 241, 242)"
    const { restore } = startAttachDrag()
    await tick()
    expect(chipSpecs()[0].style.background).toBe("rgb(240, 241, 242)")
    document.body.style.backgroundColor = ""
    restore()
  })

  it("restyles the chip from the drag avatar once when the pointer first leaves the window", async () => {
    const { restore } = startAttachDrag()
    await tick()
    const avatar = document.createElement("div")
    avatar.setAttribute("data-test", "tab-drag-avatar")
    avatar.style.background = "rgb(20, 30, 40)"
    avatar.style.color = "rgb(50, 60, 70)"
    avatar.style.borderTopWidth = "2px"
    avatar.style.borderTopStyle = "solid"
    avatar.style.borderTopColor = "rgb(80, 90, 100)"
    avatar.style.fontSize = "13px"
    avatar.style.fontFamily = "Inter"
    const icon = document.createElement("span")
    icon.style.color = "rgb(1, 2, 3)"
    icon.style.setProperty("mask-image", 'url("tab.svg")')
    avatar.append(icon)
    document.body.append(avatar)

    const out = outside()
    await go(out.x, out.y)
    expect(chipSpecs()).toHaveLength(2)
    expect(chipSpecs()[1]).toMatchObject({
      visible: true,
      style: {
        background: "rgb(20, 30, 40)",
        color: "rgb(50, 60, 70)",
        border: "2px solid rgb(80, 90, 100)",
        font: "13px Inter",
        iconMask: 'url("tab.svg")',
        iconColor: "rgb(1, 2, 3)",
      },
    })

    avatar.style.color = "rgb(99, 99, 99)"
    await go(60, 12)
    expect(chipSpecs()).toHaveLength(3)
    expect(chipSpecs()[2]).toMatchObject({ visible: false, style: { color: "rgb(50, 60, 70)" } })
    avatar.remove()
    restore()
  })

  it("sends visible true once on leaving the window and false once on returning, not per move", async () => {
    const { restore } = startAttachDrag()
    await tick()
    expect(chipSpecs()).toHaveLength(1)
    await go(60, 12)
    expect(chipSpecs()).toHaveLength(1)

    const out = outside()
    await go(out.x, out.y)
    expect(chipSpecs()).toHaveLength(2)
    expect(chipSpecs()[1]).toMatchObject({ visible: true, title: "Seven", width: 120, height: 32 })
    expect(chipSpecs()[1].style).toEqual(chipSpecs()[0].style)
    await go(out.x + 30, out.y + 5)
    expect(chipSpecs()).toHaveLength(2)

    await go(60, 12)
    expect(chipSpecs()).toHaveLength(3)
    expect(chipSpecs()[2]).toMatchObject({ visible: false })
    await go(80, 12)
    up(80, 12)
    await tick()
    expect(chipSpecs()).toHaveLength(4)
    expect(chipSpecs()[3]).toBe(null)
    restore()
  })

  it("hides the chip exactly once on every way a drag can end", async () => {
    const cases = [
      ["dropping inside", () => up(70, 12), [false, true, false, null]],
      [
        "dropping outside",
        () => up(outside().x, outside().y, { screenX: 500, screenY: 100 }),
        [false, true, null],
      ],
      [
        "Escape",
        () => window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true })),
        [false, true, null],
      ],
      ["window blur", () => window.dispatchEvent(new Event("blur")), [false, true, null]],
      [
        "context menu",
        () =>
          window.dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true })),
        [false, true, null],
      ],
      ["lost capture", (el) => el.listeners.get("lostpointercapture")?.(), [false, true, null]],
      [
        "pointercancel",
        () => window.dispatchEvent(pointerEvent("pointercancel", outside().x, outside().y)),
        [false, true, null],
      ],
    ]
    for (const [name, end, expected] of cases) {
      const { el, restore } = startAttachDrag()
      const out = outside()
      await go(out.x, out.y)
      expect(seen(), name).toEqual([false, true])
      end(el)
      await tick()
      expect(seen(), name).toEqual(expected)
      end(el)
      await tick()
      expect(seen(), name).toEqual(expected)
      restore()
    }
  })

  it("stops calling the chip when the shell answers false, and does not ask on the next drag", async () => {
    invoke.mockImplementation(async (name) => name !== "popout_chip")
    const { drag, restore } = startAttachDrag()
    await tick()
    expect(chipSpecs()).toHaveLength(1)
    const out = outside()
    await go(out.x, out.y)
    await go(60, 12)
    await go(out.x, out.y)
    up(out.x, out.y, { screenX: 500, screenY: 100 })
    await tick()
    expect(chipSpecs()).toHaveLength(1)

    const tabs = useTabsStore()
    tabs.openTab({ kind: "attach", id: "attach:graph-7", target: "graph-7" })
    const el = tabElement()
    drag.onTabPointerDown(down(el, 30, 12), tabs.focusedGroupId, "attach:graph-7", {
      title: "Seven",
      scope: "graph-7",
    })
    await go(50, 12)
    await go(out.x, out.y)
    up(out.x, out.y, { screenX: 500, screenY: 100 })
    await tick()
    expect(chipSpecs()).toHaveLength(1)
    restore()
  })

  it("queues chip calls so each waits for the previous one", async () => {
    const pending = []
    invoke.mockImplementation((name) =>
      name === "popout_chip"
        ? new Promise((resolve) => pending.push(resolve))
        : Promise.resolve(true),
    )
    const { restore } = startAttachDrag()
    await tick()
    expect(seen()).toEqual([false])

    const out = outside()
    move(out.x, out.y)
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))
    await tick()
    expect(seen()).toEqual([false])

    pending[0](true)
    await tick()
    expect(seen()).toEqual([false, true])
    pending[1](true)
    await tick()
    expect(seen()).toEqual([false, true, null])
    restore()
  })

  it("skips a queued chip call when the warm-up answered false", async () => {
    const pending = []
    invoke.mockImplementation((name) =>
      name === "popout_chip"
        ? new Promise((resolve) => pending.push(resolve))
        : Promise.resolve(true),
    )
    const { restore } = startAttachDrag()
    const out = outside()
    move(out.x, out.y)
    await tick()
    pending[0](false)
    await tick()
    expect(seen()).toEqual([false])
    restore()
  })

  it("never calls the chip for a tab that is not a session", async () => {
    const { g1 } = seedTwoGroups()
    const drag = useSplitDrag()
    const restore = fakePointAt(document.body)
    startDrag(drag, tabElement(), g1, "code-editor:a")
    await go(outside().x, outside().y)
    up(outside().x, outside().y)
    await tick()
    expect(chipSpecs()).toHaveLength(0)
    restore()
  })
})

describe("useSplitDrag — a session window dragged over the main window", () => {
  let invoke
  const ghostCalls = () => invoke.mock.calls.filter(([name]) => name === "popout_ghost")

  beforeEach(() => {
    invoke = vi.fn(async () => true)
    window.__TAURI_INTERNALS__ = { invoke }
  })

  const windowRow = () => ROW

  it("opens a gap while the window is over a strip and ghosts the window once per entry", () => {
    const { g1 } = seedTwoGroups()
    const drag = useSplitDrag()
    const restorePoint = fakePointAt(stripOver(g1))
    drag.registerStrip(g1, () => ITEMS, windowRow)

    drag.onPopoutHover({ scope: "graph-9", x: 120, y: 10 })
    expect(drag.stripHover.value).toMatchObject({
      groupId: g1,
      scope: "graph-9",
      draggedId: null,
      index: 1,
    })
    expect(ghostCalls()).toEqual([["popout_ghost", { args: ["graph-9", true] }]])

    drag.onPopoutHover({ scope: "graph-9", x: 250, y: 10 })
    expect(drag.stripHover.value.index).toBe(3)
    expect(ghostCalls()).toHaveLength(1)

    drag.onPopoutHover({ scope: "graph-9", x: null, y: null })
    expect(drag.stripHover.value).toBe(null)
    expect(ghostCalls()).toEqual([
      ["popout_ghost", { args: ["graph-9", true] }],
      ["popout_ghost", { args: ["graph-9", false] }],
    ])
    restorePoint()
  })

  it("leaves the tabs alone while the window is outside every strip", () => {
    const { g1 } = seedTwoGroups()
    const drag = useSplitDrag()
    drag.registerStrip(g1, () => ITEMS, windowRow)
    const restorePoint = fakePointAt(document.body)
    drag.onPopoutHover({ scope: "graph-9", x: 120, y: 10 })
    expect(drag.stripHover.value).toBe(null)
    expect(invoke).not.toHaveBeenCalled()
    restorePoint()
  })

  it("places the session at the slot on release, activates it and docks the window", () => {
    const { tabs, g1 } = seedTwoGroups()
    const drag = useSplitDrag()
    const restorePoint = fakePointAt(stripOver(g1))
    drag.registerStrip(g1, () => ITEMS, windowRow)

    drag.onPopoutHover({ scope: "graph-9", x: 120, y: 10 })
    drag.onPopoutRelease({ scope: "graph-9", x: 120, y: 10 })
    expect(tabs.tabGroups[g1].tabIds).toEqual(["dashboard", "attach:graph-9", "code-editor:a"])
    expect(tabs.tabGroups[g1].activeId).toBe("attach:graph-9")
    expect(tabs.focusedGroupId).toBe(g1)
    expect(drag.stripHover.value).toBe(null)
    expect(drag.settling.value).toBe(true)
    const calls = invoke.mock.calls.map(([name, payload]) => [name, payload.args])
    expect(calls).toContainEqual(["popout_ghost", ["graph-9", false]])
    expect(calls).toContainEqual(["popout_dock", ["graph-9"]])
    restorePoint()
  })

  it("closes the gap and un-ghosts the window when a release lands outside every strip", () => {
    const { tabs, g1 } = seedTwoGroups()
    const drag = useSplitDrag()
    drag.registerStrip(g1, () => ITEMS, windowRow)
    const restoreStrip = fakePointAt(stripOver(g1))
    drag.onPopoutHover({ scope: "graph-9", x: 120, y: 10 })
    expect(drag.stripHover.value).not.toBe(null)
    restoreStrip()
    const restoreBody = fakePointAt(document.body)
    drag.onPopoutRelease({ scope: "graph-9", x: 120, y: 10 })
    expect(drag.stripHover.value).toBe(null)
    expect(tabs.byId["attach:graph-9"]).toBeUndefined()
    expect(ghostCalls()).toEqual([
      ["popout_ghost", { args: ["graph-9", true] }],
      ["popout_ghost", { args: ["graph-9", false] }],
    ])
    expect(invoke).not.toHaveBeenCalledWith("popout_dock", expect.anything())
    restoreBody()
  })

  it("clears the hover and resets the ghost state when the window closes mid-hover", () => {
    const { g1 } = seedTwoGroups()
    const drag = useSplitDrag()
    drag.registerStrip(g1, () => ITEMS, windowRow)
    const restorePoint = fakePointAt(stripOver(g1))
    drag.onPopoutHover({ scope: "graph-9", x: 120, y: 10 })
    drag.onPopoutReturn("graph-9")
    expect(drag.stripHover.value).toBe(null)
    expect(ghostCalls()).toEqual([["popout_ghost", { args: ["graph-9", true] }]])

    drag.onPopoutHover({ scope: "graph-9", x: 120, y: 10 })
    expect(ghostCalls()).toEqual([
      ["popout_ghost", { args: ["graph-9", true] }],
      ["popout_ghost", { args: ["graph-9", true] }],
    ])
    restorePoint()
  })

  it("reads the strip's content coordinates after it scrolls", () => {
    const { g1 } = seedTwoGroups()
    const drag = useSplitDrag()
    drag.registerStrip(
      g1,
      () => ITEMS,
      () => ({ left: 100, right: 400, top: 5, height: 32, scrollLeft: 150 }),
    )
    const restorePoint = fakePointAt(stripOver(g1))
    drag.onPopoutHover({ scope: "graph-9", x: 104, y: 10 })
    // 104 - 100 + 150 = 154 in content coordinates: past dashboard (45) and a (140).
    expect(drag.stripHover.value.index).toBe(2)
    restorePoint()
  })

  it("counts an existing tab of the session as the dragged one in its own strip", () => {
    const { tabs, g1 } = seedTwoGroups()
    tabs.activateTab("code-editor:a")
    tabs.openTab({ kind: "attach", id: "attach:graph-9", target: "graph-9" })
    tabs.moveTabToGroup(g1, "attach:graph-9", g1, 1)
    const items = [
      { id: "dashboard", left: 0, width: 90 },
      { id: "attach:graph-9", left: 90, width: 100 },
      { id: "code-editor:a", left: 190, width: 100 },
    ]
    const drag = useSplitDrag()
    const restorePoint = fakePointAt(stripOver(g1))
    drag.registerStrip(g1, () => items, windowRow)

    drag.onPopoutHover({ scope: "graph-9", x: 200, y: 10 })
    expect(drag.stripHover.value.draggedId).toBe("attach:graph-9")
    expect(drag.stripHover.value.index).toBe(1)
    drag.onPopoutRelease({ scope: "graph-9", x: 200, y: 10 })
    expect(tabs.tabGroups[g1].tabIds).toEqual(["dashboard", "attach:graph-9", "code-editor:a"])
    expect(tabs.tabGroups[g1].activeId).toBe("attach:graph-9")
    restorePoint()
  })

  it("moves the session's tab from another group and keeps that group's active tab", () => {
    const { tabs, g1, g2 } = seedTwoGroups()
    tabs.activateTab("code-editor:a")
    tabs.openTab({ kind: "attach", id: "attach:graph-9", target: "graph-9" })
    expect(tabs.tabGroups[g1].tabIds).toContain("attach:graph-9")
    const drag = useSplitDrag()
    drag.registerStrip(g1, () => ITEMS, windowRow)
    drag.registerStrip(g2, () => [{ id: "code-editor:b", left: 0, width: 100 }], windowRow)
    const restorePoint = fakePointAt(stripOver(g2))
    drag.onPopoutRelease({ scope: "graph-9", x: 10, y: 10 })
    expect(tabs.tabGroups[g2].tabIds).toEqual(["attach:graph-9", "code-editor:b"])
    expect(tabs.tabGroups[g1].tabIds).toEqual(["dashboard", "code-editor:a"])
    expect(tabs.tabGroups[g1].activeId).toBe("code-editor:a")
    expect(tabs.tabGroups[g2].activeId).toBe("attach:graph-9")
    expect(tabs.focusedGroupId).toBe(g2)
    restorePoint()
  })

  it("ignores popout hover and release for the scope of the tab being dragged locally", () => {
    const { g1 } = seedTwoGroups()
    const tabs = useTabsStore()
    tabs.activateTab("dashboard")
    tabs.openTab({ kind: "attach", id: "attach:graph-7", target: "graph-7" })
    const drag = useSplitDrag()
    drag.registerStrip(
      g1,
      () => ITEMS,
      () => ROW,
    )
    const restore = fakePointAt(stripOver(g1))
    const el = tabElement()
    drag.onTabPointerDown(down(el, 12, 14), g1, "attach:graph-7", {
      title: "Seven",
      scope: "graph-7",
    })
    move(30, 14)
    expect(drag.stripHover.value).toMatchObject({ scope: null, draggedId: "attach:graph-7" })

    drag.onPopoutHover({ scope: "graph-7", x: 250, y: 10 })
    expect(drag.stripHover.value).toMatchObject({ scope: null, draggedId: "attach:graph-7" })
    drag.onPopoutRelease({ scope: "graph-7", x: 250, y: 10 })
    expect(invoke.mock.calls.filter(([name]) => name === "popout_dock")).toHaveLength(0)
    expect(tabs.tabGroups[g1].tabIds).toEqual(["dashboard", "code-editor:a", "attach:graph-7"])
    up(250, 10)
    restore()
  })
})

describe("useSplitDrag — settling", () => {
  it("marks a strip drop and a content split as settling for two frames", () => {
    const { g1, g2 } = seedTwoGroups()
    const drag = useSplitDrag()
    drag.registerStrip(
      g1,
      () => ITEMS,
      () => ROW,
    )
    const restoreStrip = fakePointAt(stripOver(g1))
    startDrag(drag, tabElement(), g1, "code-editor:a")
    move(250, 10)
    expect(drag.settling.value).toBe(false)
    up(250, 10)
    expect(drag.settling.value).toBe(true)
    flushFrame()
    expect(drag.settling.value).toBe(true)
    flushFrame()
    expect(drag.settling.value).toBe(false)
    restoreStrip()

    const restoreContent = fakePointAt(contentOver(g2))
    startDrag(drag, tabElement(), g1, "code-editor:a")
    move(395, 150)
    up(395, 150)
    expect(drag.settling.value).toBe(true)
    flushFrame()
    flushFrame()
    expect(drag.settling.value).toBe(false)
    restoreContent()
  })
})

describe("useSplitDrag — drag avatar", () => {
  it("follows the pointer, hides outside the window and clears on pointerup or Escape", () => {
    const { g1 } = seedTwoGroups()
    const drag = useSplitDrag()
    const el = tabElement({ left: 20, top: 4, width: 120, height: 32 })
    drag.onTabPointerDown(down(el, 30, 12), g1, "code-editor:a", {
      title: "A",
      icon: "i",
      active: true,
    })
    expect(drag.avatar.value).toBe(null)

    move(60, 40)
    expect(drag.avatar.value).toMatchObject({
      id: "code-editor:a",
      groupId: g1,
      title: "A",
      icon: "i",
      active: true,
      width: 120,
      height: 32,
      grabX: 10,
      grabY: 8,
      x: 60,
      y: 40,
      visible: true,
    })
    move(window.innerWidth + 10, 20)
    expect(drag.avatar.value.visible).toBe(false)
    move(300, 200)
    expect(drag.avatar.value).toMatchObject({ x: 300, y: 200, visible: true })
    up(300, 200)
    expect(drag.avatar.value).toBe(null)

    startDrag(drag, tabElement(), g1, "code-editor:a")
    expect(drag.avatar.value).not.toBe(null)
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))
    expect(drag.avatar.value).toBe(null)
  })
})

describe("useSplitDrag — interrupted drags", () => {
  it("cancels the drag when the window loses focus or a pointermove reports no held button", () => {
    const { tabs, g1, g2 } = seedTwoGroups()
    const drag = useSplitDrag()
    const restore = fakePointAt(contentOver(g2))

    startDrag(drag, tabElement(), g1, "code-editor:a")
    move(395, 150)
    expect(drag.hoverEdge.value).not.toBe(null)
    window.dispatchEvent(new Event("blur"))
    expect(drag.dragging.value).toBe(null)
    expect(drag.hoverEdge.value).toBe(null)
    expect(drag.avatar.value).toBe(null)
    expect(grabbing()).toBe(false)

    startDrag(drag, tabElement(), g1, "code-editor:a")
    move(395, 150)
    move(395, 150, { buttons: 0 })
    expect(drag.dragging.value).toBe(null)
    expect(drag.hoverEdge.value).toBe(null)
    expect(tabs.tabGroups[g1].tabIds).toEqual(["dashboard", "code-editor:a"])
    restore()
  })

  it("swallows the context menu and Escape, and other handlers do not see Escape", () => {
    const { g1, g2 } = seedTwoGroups()
    const drag = useSplitDrag()
    const restore = fakePointAt(contentOver(g2))

    startDrag(drag, tabElement(), g1, "code-editor:a")
    move(395, 150)
    const menu = new MouseEvent("contextmenu", { bubbles: true, cancelable: true })
    window.dispatchEvent(menu)
    expect(menu.defaultPrevented).toBe(true)
    expect(drag.dragging.value).toBe(null)

    startDrag(drag, tabElement(), g1, "code-editor:a")
    const other = vi.fn()
    document.body.addEventListener("keydown", other)
    const escape = new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true })
    document.body.dispatchEvent(escape)
    expect(escape.defaultPrevented).toBe(true)
    expect(other).not.toHaveBeenCalled()
    expect(drag.dragging.value).toBe(null)
    document.body.removeEventListener("keydown", other)
    restore()
  })

  it("refuses touch pointers and keeps the first pointer of a drag", () => {
    const { g1 } = seedTwoGroups()
    const drag = useSplitDrag()
    const el = tabElement()
    drag.onTabPointerDown(down(el, 10, 10, { pointerType: "touch" }), g1, "code-editor:a", {
      title: "a",
    })
    move(40, 10)
    expect(drag.dragging.value).toBe(null)
    expect(grabbing()).toBe(false)
    up(40, 10)

    const first = tabElement()
    const second = tabElement()
    drag.onTabPointerDown(down(first, 10, 10), g1, "code-editor:a", { title: "a" })
    drag.onTabPointerDown(down(second, 60, 10, { pointerId: 2 }), g1, "code-editor:b", {
      title: "b",
    })
    move(30, 10)
    expect(drag.dragging.value).toEqual({ srcGroupId: g1, tab: "code-editor:a" })
    expect(first.captured).toEqual([1])
    expect(second.captured).toEqual([])
    up(30, 10)
  })

  it("swallows only the click that follows a drag, and clears it on the next turn", async () => {
    const { g1 } = seedTwoGroups()
    const drag = useSplitDrag()
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))
    expect(drag.consumeClick()).toBe(false)

    const el = tabElement()
    startDrag(drag, el, g1, "code-editor:a")
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))
    expect(drag.consumeClick()).toBe(false)

    const again = tabElement()
    startDrag(drag, again, g1, "code-editor:a")
    up(20, 10)
    expect(drag.consumeClick()).toBe(true)
    expect(drag.consumeClick()).toBe(false)

    startDrag(drag, again, g1, "code-editor:a")
    up(20, 10)
    await tick()
    expect(drag.consumeClick()).toBe(false)

    drag.onTabPointerDown(down(el, 10, 10), null, "code-editor:a", { title: "a" })
    move(40, 10)
    expect(drag.dragging.value).toBe(null)
    expect(drag.consumeClick()).toBe(false)
    up(40, 10)
  })
})

describe("useSplitDrag — strip registration", () => {
  it("drops only its own entry, even when an id is registered twice", () => {
    const drag = useSplitDrag()
    const register = (id) =>
      drag.registerStrip(
        id,
        () => [],
        () => ROW,
      )
    const first = register("tg_a")
    const second = register("tg_a")
    const offB = register("tg_b")
    expect(_registeredStripIds()).toEqual(["tg_a", "tg_b"])
    first()
    expect(_registeredStripIds()).toEqual(["tg_a", "tg_b"])
    second()
    expect(_registeredStripIds()).toEqual(["tg_b"])
    offB()
    expect(_registeredStripIds()).toEqual([])
  })
})
