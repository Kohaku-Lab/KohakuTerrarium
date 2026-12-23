import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { nextTick } from "vue"

import RailItem from "@/features/shell/rail/RailItem.vue"
import RailContextMenu from "@/features/shell/rail/RailContextMenu.vue"
import TabItem from "@/features/shell/tabs/strip/TabItem.vue"
import TabContextMenu from "@/features/shell/tabs/strip/TabContextMenu.vue"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

const stubs = { ActionButtons: { template: "<div />" } }

enableAutoUnmount(afterEach)

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
})

afterEach(() => {
  delete window.__TAURI_INTERNALS__
  document.documentElement.style.zoom = ""
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

function tauri() {
  const invoke = vi.fn(async () => true)
  window.__TAURI_INTERNALS__ = { invoke }
  return invoke
}

describe("tab context menu", () => {
  const sessionTab = { id: "attach:graph-1", kind: "attach", target: "graph-1" }

  it("anchors a keyboard menu before native fallback, clamps a pointer at the edge and consumes Escape", async () => {
    const invoke = tauri().mockResolvedValue(false)
    document.documentElement.style.zoom = "1.5"
    vi.stubGlobal("innerWidth", 600)
    vi.stubGlobal("innerHeight", 450)
    const wrapper = mount(TabItem, {
      props: { tab: sessionTab },
      attachTo: document.body,
      global: { stubs },
    })
    const tab = wrapper.get(".group")
    vi.spyOn(tab.element, "getBoundingClientRect").mockReturnValue(new DOMRect(180, 30, 90, 30))
    await tab.get("button").trigger("contextmenu")
    await flushPromises()
    expect(invoke).toHaveBeenCalledWith("show_context_menu", expect.anything())
    const backdrop = wrapper.getComponent(TabContextMenu)
    expect(backdrop.classes()).toContain("z-[60]")
    const menu = backdrop.element.firstElementChild
    expect(menu.style.left).toBe("136px")
    expect(menu.style.top).toBe("40px")

    vi.spyOn(menu, "getBoundingClientRect").mockReturnValue(new DOMRect(0, 0, 180, 150))
    await tab.trigger("contextmenu", { clientX: 597, clientY: 435 })
    await flushPromises()
    expect(menu.style.left).toBe("276px")
    expect(menu.style.top).toBe("190px")
    expect(
      menu.dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true })),
    ).toBe(false)
    await nextTick()
    expect(wrapper.findComponent(TabContextMenu).exists()).toBe(true)
    const escape = new KeyboardEvent("keydown", { key: "Escape", cancelable: true, bubbles: true })
    menu.dispatchEvent(escape)
    await nextTick()
    expect(escape.defaultPrevented).toBe(true)
    expect(wrapper.findComponent(TabContextMenu).exists()).toBe(false)
  })

  it("moves a session tab into a window of its own and closes the tab", async () => {
    const invoke = tauri()
    const tabs = useTabsStore()
    tabs.openTab(sessionTab)
    const wrapper = mount(TabContextMenu, {
      props: { tab: sessionTab, index: 0, total: 1 },
      global: { stubs },
    })

    await wrapper.get('[data-test="tab-move-to-window"]').trigger("click")
    await vi.waitFor(() => expect(tabs.byId[sessionTab.id]).toBeUndefined())
    expect(invoke).toHaveBeenCalledWith("open_popout_window", expect.anything())
    expect(wrapper.emitted("close")).toBeTruthy()
  })

  it("offers nothing for tabs that are not sessions or without a shell that can", () => {
    tauri()
    const settings = mount(TabContextMenu, {
      props: { tab: { id: "settings", kind: "settings" }, index: 0, total: 1 },
      global: { stubs },
    })
    expect(settings.find('[data-test="tab-move-to-window"]').exists()).toBe(false)

    delete window.__TAURI_INTERNALS__
    const browser = mount(TabContextMenu, {
      props: { tab: sessionTab, index: 0, total: 1 },
      global: { stubs },
    })
    expect(browser.find('[data-test="tab-move-to-window"]').exists()).toBe(false)
  })
})

describe("rail context menu", () => {
  const instance = { id: "i1", graph_id: "graph-1", config_name: "alpha" }

  function mountRow(stubTeleport = false) {
    return mount(RailItem, {
      props: { instance: { ...instance, is_live: true, runtime_id: "graph-1" } },
      global: { stubs: { ...stubs, teleport: stubTeleport } },
    })
  }

  function expectPosition(menu, left, top) {
    expect(menu.element.style.left).toBe(`${left}px`)
    expect(menu.element.style.top).toBe(`${top}px`)
  }

  it.each([false, true])(
    "keeps secondary clicks inside and dismisses without activating the row (stub Teleport: %s)",
    async (stubTeleport) => {
      const wrapper = mountRow(stubTeleport)
      const tabs = useTabsStore()
      const open = vi.spyOn(tabs, "openSurface")
      const activate = vi.spyOn(tabs, "activateTab")
      for (const dismiss of ["click", "contextmenu", "Escape"]) {
        await wrapper.trigger("contextmenu", { clientX: 43, clientY: 611 })
        const menu = wrapper.getComponent(RailContextMenu)
        expectPosition(menu.get(".rail-menu"), 43, 611)
        expect(menu.classes()).toContain("z-[60]")
        if (!stubTeleport) expect(menu.element.parentElement).toBe(document.body)

        const inside = new MouseEvent("contextmenu", { bubbles: true, cancelable: true })
        menu.get(".rail-menu > div").element.dispatchEvent(inside)
        await nextTick()
        expect(inside.defaultPrevented).toBe(true)
        expect(menu.emitted("close")).toBeUndefined()
        if (dismiss === "Escape") {
          window.dispatchEvent(new KeyboardEvent("keydown", { key: dismiss }))
          await nextTick()
        } else {
          await menu.trigger(dismiss)
        }
        expect(wrapper.findComponent(RailContextMenu).exists()).toBe(false)
      }
      expect(open).not.toHaveBeenCalled()
      expect(activate).not.toHaveBeenCalled()
    },
  )

  it("closes on Escape before an earlier chat interruption listener and releases the key on close", async () => {
    const interrupt = vi.fn()
    const onKeydown = (event) => {
      if (!event.defaultPrevented && event.key === "Escape") interrupt()
    }
    window.addEventListener("keydown", onKeydown)
    try {
      const wrapper = mountRow()
      await wrapper.trigger("contextmenu", { clientX: 43, clientY: 611 })
      const menu = wrapper.getComponent(RailContextMenu)
      const escape = new KeyboardEvent("keydown", {
        key: "Escape",
        bubbles: true,
        cancelable: true,
      })
      menu.get(".rail-menu").element.dispatchEvent(escape)
      await nextTick()
      expect(wrapper.findComponent(RailContextMenu).exists()).toBe(false)
      expect(interrupt).not.toHaveBeenCalled()
      expect(escape.defaultPrevented).toBe(true)

      const nextEscape = new KeyboardEvent("keydown", {
        key: "Escape",
        bubbles: true,
        cancelable: true,
      })
      document.body.dispatchEvent(nextEscape)
      expect(interrupt).toHaveBeenCalledOnce()
      expect(nextEscape.defaultPrevented).toBe(false)
    } finally {
      window.removeEventListener("keydown", onKeydown)
    }
  })

  it.each([0, undefined])(
    "anchors a keyboard context menu to the row when the native menu falls back (detail: %s)",
    async (detail) => {
      const invoke = tauri().mockResolvedValue(false)
      const wrapper = mountRow()
      vi.spyOn(wrapper.element, "getBoundingClientRect").mockReturnValue(
        new DOMRect(30, 200, 40, 32),
      )
      const event = new MouseEvent("contextmenu", {
        clientX: 0,
        clientY: 0,
        bubbles: true,
        cancelable: true,
      })
      Object.defineProperty(event, "detail", { value: detail })
      wrapper.get("button").element.dispatchEvent(event)
      await flushPromises()
      expect(invoke).toHaveBeenCalledWith("show_context_menu", expect.anything())
      expectPosition(wrapper.getComponent(RailContextMenu).get(".rail-menu"), 50, 232)
    },
  )

  it.each([
    [1, 120, 96, 436, 372],
    [1.5, 80, 64, 236, 148],
    [0.8, 150, 120, 586, 465],
  ])("places and bounds the menu at %sx zoom", async (zoom, left, top, edgeLeft, edgeTop) => {
    document.documentElement.style.zoom = String(zoom)
    vi.stubGlobal("innerWidth", 600)
    vi.stubGlobal("innerHeight", 480)
    const wrapper = mount(RailContextMenu, { props: { instance, position: { x: 120, y: 96 } } })
    const menu = wrapper.get(".rail-menu")
    expectPosition(menu, left, top)
    vi.spyOn(menu.element, "getBoundingClientRect").mockReturnValue(
      new DOMRect(0, 0, 160 * zoom, 100 * zoom),
    )
    await wrapper.setProps({ position: { x: 594, y: 372 } })
    expectPosition(menu, edgeLeft, edgeTop)
    await wrapper.setProps({ position: { x: 594, y: 450 } })
    expectPosition(menu, edgeLeft, 450 / zoom - 100)
  })

  it("uses the measured backdrop origin, scale and client area and clamps after resize", async () => {
    const wrapper = mount(RailContextMenu, { props: { instance, position: { x: 625, y: 414 } } })
    const menu = wrapper.get(".rail-menu")
    const backdrop = wrapper.element
    vi.spyOn(backdrop, "getBoundingClientRect").mockReturnValue(new DOMRect(10, 30, 660, 400))
    Object.defineProperties(backdrop, {
      offsetWidth: { value: 440 },
      offsetHeight: { value: 320 },
      clientWidth: { configurable: true, value: 420 },
      clientHeight: { configurable: true, value: 316 },
    })
    Object.defineProperties(menu.element, {
      offsetWidth: { value: 100 },
      offsetHeight: { value: 80 },
    })
    await flushPromises()
    expectPosition(menu, 316, (414 - 30) / 1.25 - 80)

    Object.defineProperties(backdrop, { clientWidth: { value: 60 }, clientHeight: { value: 40 } })
    window.dispatchEvent(new Event("resize"))
    await nextTick()
    expectPosition(menu, 4, 4)
  })

  it("repositions when zoom changes the observed backdrop without a window resize", async () => {
    let notify
    const observe = vi.fn()
    vi.stubGlobal(
      "ResizeObserver",
      class {
        constructor(callback) {
          notify = callback
          this.observe = observe
          this.disconnect = vi.fn()
        }
      },
    )
    let zoom = 1
    const wrapper = mount(RailContextMenu, { props: { instance, position: { x: 120, y: 96 } } })
    const menu = wrapper.get(".rail-menu")
    const backdrop = wrapper.element
    vi.spyOn(backdrop, "getBoundingClientRect").mockReturnValue(new DOMRect(0, 0, 600, 480))
    Object.defineProperties(backdrop, {
      offsetWidth: { get: () => 600 / zoom },
      offsetHeight: { get: () => 480 / zoom },
      clientWidth: { get: () => 600 / zoom },
      clientHeight: { get: () => 480 / zoom },
    })
    Object.defineProperties(menu.element, {
      offsetWidth: { value: 160 },
      offsetHeight: { value: 100 },
    })
    await flushPromises()
    expectPosition(menu, 120, 96)
    expect(observe).toHaveBeenCalledWith(menu.element, { box: "border-box" })
    expect(observe).toHaveBeenCalledWith(backdrop)

    zoom = 1.5
    document.documentElement.style.zoom = String(zoom)
    notify([{ target: backdrop }])
    await nextTick()
    expectPosition(menu, 80, 64)
  })

  it("flips when new menu rows exceed the space below the pointer and stops observing on close", async () => {
    let notify
    const observe = vi.fn()
    const disconnect = vi.fn()
    vi.stubGlobal(
      "ResizeObserver",
      class {
        constructor(callback) {
          notify = callback
          this.observe = observe
          this.disconnect = disconnect
        }
      },
    )
    vi.stubGlobal("innerHeight", 500)
    const wrapper = mount(RailContextMenu, { props: { instance, position: { x: 60, y: 350 } } })
    const menu = wrapper.get(".rail-menu")
    const measure = vi
      .spyOn(menu.element, "getBoundingClientRect")
      .mockReturnValue(new DOMRect(0, 0, 160, 120))
    await flushPromises()
    expectPosition(menu, 60, 350)
    expect(observe.mock.calls[0][0]).toBe(menu.element)
    measure.mockReturnValue(new DOMRect(0, 0, 160, 180))
    notify()
    await nextTick()
    expectPosition(menu, 60, 170)
    wrapper.unmount()
    expect(disconnect).toHaveBeenCalledOnce()
  })

  it("opens a session in a window of its own and keeps it open here", async () => {
    const invoke = tauri()
    const wrapper = mount(RailContextMenu, {
      props: { instance, position: { x: 40, y: 80 } },
      global: { stubs },
    })

    await wrapper.get('[data-test="rail-open-in-window"]').trigger("click")
    expect(invoke).toHaveBeenCalledWith("open_popout_window", {
      args: [expect.objectContaining({ scope: "graph-1", title: "alpha" })],
    })
    expect(wrapper.emitted("close")).toBeTruthy()
  })

  it("offers nothing in a browser", () => {
    const wrapper = mount(RailContextMenu, {
      props: { instance },
      global: { stubs },
    })
    expect(wrapper.find('[data-test="rail-open-in-window"]').exists()).toBe(false)
    expectPosition(wrapper.get(".rail-menu"), 4, 4)
  })
})
