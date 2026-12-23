import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { defineComponent, nextTick, watchEffect } from "vue"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import {
  POPOUT_COMMAND_ID,
  focusedSession,
  moveTabToWindow,
  popOutFocusedSession,
  popOutInstance,
  useDesktopPopout,
} from "@/features/shell/popout/useDesktopPopout"
import { useInstancesStore } from "@/features/shell/store/instances"
import { usePaletteStore } from "@/features/shell/palette/palette"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { _resetForTests, useSplitDrag } from "@/features/shell/tabs/strip/useSplitDrag"
import {
  POPOUT_HOVER_EVENT,
  POPOUT_LABEL_PREFIX,
  POPOUT_RELEASE_EVENT,
  POPOUT_RETURN_EVENT,
  dragOutPosition,
  popOutSession,
  popoutLabel,
  popoutScopeFromSearch,
} from "@/features/shell/popout/popout"

function fakePointAt(el) {
  const before = document.elementFromPoint
  document.elementFromPoint = () => el
  return () => {
    if (before) document.elementFromPoint = before
    else delete document.elementFromPoint
  }
}

function tauri() {
  const invoke = vi.fn(async () => true)
  window.__TAURI_INTERNALS__ = { invoke }
  return invoke
}

function showSession(target = "graph-1") {
  const tabs = useTabsStore()
  tabs.openTab({ kind: "attach", id: `attach:${target}`, target })
  tabs.activateTab(`attach:${target}`)
}

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
})

afterEach(() => {
  delete window.__TAURI_INTERNALS__
})

describe("popout helpers", () => {
  it("name the window after the session and read the session from the address", () => {
    expect(popoutLabel("graph-1")).toMatch(/^popout-graph-1-[a-z0-9]{8}$/)
    expect(popoutLabel("graph-1")).toBe(popoutLabel("graph-1"))
    expect(popoutLabel("graph-2")).not.toBe(popoutLabel("graph-1"))
    expect(popoutLabel("x".repeat(200)).length - POPOUT_LABEL_PREFIX.length).toBeLessThanOrEqual(48)
    expect(popoutScopeFromSearch("?kt_popout=graph%201")).toBe("graph 1")
    expect(popoutScopeFromSearch("?kt_overlay=x")).toBeNull()
  })

  it("open through the shell only where it can", async () => {
    expect(await popOutSession("graph-1")).toBe(false)
    const invoke = tauri()
    expect(await popOutSession("")).toBe(false)
    expect(await popOutSession("graph-1", "My session")).toBe(true)
    expect(invoke).toHaveBeenLastCalledWith("open_popout_window", {
      args: [{ label: popoutLabel("graph-1"), scope: "graph-1", title: "My session" }],
    })
    await popOutSession("graph-1")
    expect(invoke.mock.calls.at(-1)[1].args[0].title).toBe("KohakuTerrarium")
  })
})

describe("moving sessions into windows", () => {
  it("passes a drop position to the shell only when it is a pair of numbers", async () => {
    const invoke = tauri()
    await popOutSession("graph-1", "S", { x: 100.6, y: 40.2 })
    expect(invoke.mock.calls.at(-1)[1].args[0]).toMatchObject({ x: 101, y: 40 })
    await popOutSession("graph-1", "S", { x: 100 })
    expect(invoke.mock.calls.at(-1)[1].args[0]).not.toHaveProperty("x")
    await popOutSession("graph-1", "S", null)
    expect(invoke.mock.calls.at(-1)[1].args[0]).not.toHaveProperty("y")
  })

  it("closes the tab only after the window opened", async () => {
    const tabs = useTabsStore()
    showSession("graph-5")
    const tab = tabs.byId["attach:graph-5"]
    let invoke = tauri()
    expect(await moveTabToWindow(tab, { x: 5, y: 6 })).toBe(true)
    expect(invoke.mock.calls[0][1].args[0]).toMatchObject({ scope: "graph-5", x: 5, y: 6 })
    expect(tabs.byId["attach:graph-5"]).toBeUndefined()

    showSession("graph-6")
    invoke = vi.fn(async () => false)
    window.__TAURI_INTERNALS__ = { invoke }
    expect(await moveTabToWindow(tabs.byId["attach:graph-6"])).toBe(false)
    expect(tabs.byId["attach:graph-6"]).toBeTruthy()

    tabs.openTab({ kind: "settings", id: "settings" })
    expect(await moveTabToWindow(tabs.byId.settings)).toBe(false)
    expect(await moveTabToWindow(null)).toBe(false)
    expect(tabs.byId.settings).toBeTruthy()
  })

  it("opens a listed session by its graph, titled by its name", async () => {
    const invoke = tauri()
    expect(await popOutInstance({ graph_id: "g1", id: "i1", session_name: "Alpha" })).toBe(true)
    expect(invoke.mock.calls[0][1].args[0]).toMatchObject({ scope: "g1", title: "Alpha" })
    await popOutInstance({ id: "i2", config_name: "Beta" })
    expect(invoke.mock.calls[1][1].args[0]).toMatchObject({ scope: "i2", title: "Beta" })
    expect(await popOutInstance({})).toBe(false)
  })

  it("places a dragged-out window under the pointer", () => {
    expect(dragOutPosition({ screenX: 500, screenY: 300 })).toEqual({ x: 380, y: 284 })
  })

  it("shows a session in the main window when its window hands it back", async () => {
    tauri()
    const wrapper = mount(
      defineComponent({
        setup() {
          useDesktopPopout()
          return () => null
        },
      }),
    )
    await nextTick()
    window.dispatchEvent(new CustomEvent(POPOUT_RETURN_EVENT, { detail: { scope: "graph-8" } }))
    const tabs = useTabsStore()
    expect(tabs.byId["attach:graph-8"]).toMatchObject({ kind: "attach", target: "graph-8" })
    expect(tabs.focusedGroup.activeId).toBe("attach:graph-8")

    wrapper.unmount()
    window.dispatchEvent(new CustomEvent(POPOUT_RETURN_EVENT, { detail: { scope: "graph-9" } }))
    expect(tabs.byId["attach:graph-9"]).toBeUndefined()
  })
})

describe("the focused session", () => {
  it("is the attach tab in the focused group, titled from its instance", () => {
    expect(focusedSession()).toBeNull()
    showSession("graph-1")
    expect(focusedSession()).toEqual({ scope: "graph-1", title: "" })

    useInstancesStore().list = [{ id: "graph-1", graph_id: "graph-1", session_name: "Refactor" }]
    expect(focusedSession()).toEqual({ scope: "graph-1", title: "Refactor" })
  })

  it("is nothing while a non-session tab is focused", () => {
    const tabs = useTabsStore()
    tabs.openTab({ kind: "settings", id: "settings" })
    tabs.activateTab("settings")
    expect(focusedSession()).toBeNull()
  })

  it("pops out only when there is a session", async () => {
    const invoke = tauri()
    expect(await popOutFocusedSession()).toBe(false)
    expect(invoke).not.toHaveBeenCalled()
    showSession("graph-9")
    expect(await popOutFocusedSession()).toBe(true)
    expect(invoke.mock.calls[0][1].args[0].scope).toBe("graph-9")
  })
})

describe("useDesktopPopout", () => {
  const Probe = defineComponent({
    setup() {
      useDesktopPopout()
      return () => null
    },
  })

  it("adds a palette command in a shell that can open session windows", async () => {
    const invoke = tauri()
    const wrapper = mount(Probe)
    await nextTick()
    const entry = usePaletteStore().commands.find((c) => c.id === POPOUT_COMMAND_ID)
    expect(entry).toBeTruthy()

    showSession("graph-3")
    entry.handler()
    await nextTick()
    expect(invoke).toHaveBeenCalledWith("open_popout_window", expect.anything())
    wrapper.unmount()
  })

  it("registers once, so effects that re-register other commands cannot retrigger it", async () => {
    tauri()
    const palette = usePaletteStore()
    const register = vi.spyOn(palette, "register")
    const Other = defineComponent({
      setup() {
        watchEffect(() => {
          palette.register({ id: "other:a", label: "A", handler: () => {} })
        })
        useDesktopPopout()
        return () => null
      },
    })
    const wrapper = mount(Other)
    for (let i = 0; i < 3; i += 1) await nextTick()
    const settled = register.mock.calls.length
    for (let i = 0; i < 20; i += 1) await nextTick()

    expect(register.mock.calls.filter(([cmd]) => cmd.id === POPOUT_COMMAND_ID)).toHaveLength(1)
    expect(register.mock.calls).toHaveLength(settled)
    wrapper.unmount()
  })

  it("offers nothing in a browser", async () => {
    const wrapper = mount(Probe)
    await nextTick()
    expect(usePaletteStore().commands.some((c) => c.id === POPOUT_COMMAND_ID)).toBe(false)
    wrapper.unmount()
  })
})

describe("session windows dragged back to the main window", () => {
  const Probe = defineComponent({
    setup() {
      useDesktopPopout()
      return () => null
    },
  })

  async function mountHover() {
    const invoke = tauri()
    const tabs = useTabsStore()
    tabs.openTab({ kind: "code-editor", id: "code-editor:a", slug: "a" })
    const g1 = tabs.focusedGroupId
    const el = document.createElement("div")
    el.setAttribute("data-tab-strip", g1)
    document.body.append(el)
    const drag = useSplitDrag()
    drag.registerStrip(
      g1,
      () => [{ id: "code-editor:a", left: 0, width: 100 }],
      () => ({ left: 0, right: 100, top: 0, height: 32, scrollLeft: 0 }),
    )
    const restorePoint = fakePointAt(el)
    const wrapper = mount(Probe)
    await nextTick()
    const fire = (name, detail) => window.dispatchEvent(new CustomEvent(name, { detail }))
    const cleanup = () => {
      wrapper.unmount()
      restorePoint()
      el.remove()
      _resetForTests()
    }
    return { invoke, tabs, g1, drag, wrapper, fire, cleanup }
  }

  it("hands hover and release events over the strips to the split drag", async () => {
    const { invoke, tabs, g1, drag, wrapper, fire, cleanup } = await mountHover()

    fire(POPOUT_HOVER_EVENT, { scope: "graph-8", x: 90, y: 10 })
    expect(drag.stripHover.value).toMatchObject({ groupId: g1, scope: "graph-8", index: 1 })
    expect(invoke).toHaveBeenCalledWith("popout_ghost", { args: ["graph-8", true] })

    fire(POPOUT_RELEASE_EVENT, { scope: "graph-8", x: 90, y: 10 })
    expect(tabs.tabGroups[g1].tabIds).toEqual(["code-editor:a", "attach:graph-8"])
    expect(tabs.tabGroups[g1].activeId).toBe("attach:graph-8")
    expect(invoke).toHaveBeenCalledWith("popout_dock", { args: ["graph-8"] })

    wrapper.unmount()
    fire(POPOUT_HOVER_EVENT, { scope: "graph-9", x: 90, y: 10 })
    expect(drag.stripHover.value).toBe(null)
    cleanup()
  })

  it("clears a hovered strip when the session window closes before a release", async () => {
    const { drag, fire, cleanup } = await mountHover()
    fire(POPOUT_HOVER_EVENT, { scope: "graph-8", x: 90, y: 10 })
    expect(drag.stripHover.value).not.toBe(null)
    fire(POPOUT_RETURN_EVENT, { scope: "graph-8" })
    expect(drag.stripHover.value).toBe(null)
    cleanup()
  })

  it("shows the session once when its window closes, even with its tab already open", async () => {
    tauri()
    const tabs = useTabsStore()
    tabs.openTab({ kind: "attach", id: "attach:graph-7", target: "graph-7" })
    tabs.openTab({ kind: "code-editor", id: "code-editor:a", slug: "a" })
    tabs.activateTab("code-editor:a")
    const wrapper = mount(Probe)
    await nextTick()

    window.dispatchEvent(new CustomEvent(POPOUT_RETURN_EVENT, { detail: { scope: "graph-7" } }))
    window.dispatchEvent(new CustomEvent(POPOUT_RETURN_EVENT, { detail: { scope: "graph-7" } }))
    const ids = Object.values(tabs.tabGroups)
      .flatMap((g) => g.tabIds)
      .filter((id) => id === "attach:graph-7")
    expect(ids).toHaveLength(1)
    expect(tabs.tabGroups[tabs.focusedGroupId].activeId).toBe("attach:graph-7")
    wrapper.unmount()
  })
})
