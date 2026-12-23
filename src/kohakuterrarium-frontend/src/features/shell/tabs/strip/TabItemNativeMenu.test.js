import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import GemHead from "@/features/gems/face/GemIcon.vue"
import { GemIcon } from "@/features/gems/lazy"
import TabItem from "@/features/shell/tabs/strip/TabItem.vue"
import { tabMenuItems } from "@/features/shell/tabs/strip/tabMenu"
import { actions, clearActions, registerAction } from "@/ext/kinds/actions"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useProjectsStore } from "@/features/shell/store/projects"
import { sessionAPI } from "@/platform/api/api"
import SessionBar from "@/features/session/bar/SessionBar.vue"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { defineComponent, h, ref } from "vue"
import { loadView } from "@/platform/pageVersion/lazyView"
import RailItem from "@/features/shell/rail/RailItem.vue"
import RailProjectSession from "@/features/shell/rail/RailProjectSession.vue"
import { CHOICE_EVENT, nativeMenuSupported, showNativeMenu } from "@/platform/desktop/nativeMenu"

const t = (key) => key

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  clearActions()
})

afterEach(() => {
  delete window.__TAURI_INTERNALS__
  clearActions()
})

const choose = (id) => window.dispatchEvent(new CustomEvent(CHOICE_EVENT, { detail: { id } }))

describe("tabMenuItems", () => {
  it("enables only the closing commands that have something to close", () => {
    const rows = (index, total, id = "t") =>
      Object.fromEntries(
        tabMenuItems({ tab: { id }, index, total, canPopOut: false, t })
          .filter((row) => row.id)
          .map((row) => [row.id, row.enabled !== false]),
      )
    expect(rows(0, 1)).toMatchObject({
      "close-left": false,
      "close-right": false,
      "close-others": false,
      close: true,
    })
    expect(rows(1, 3)).toMatchObject({ "close-left": true, "close-right": true })
    expect(rows(2, 3)["close-right"]).toBe(false)
    expect(rows(0, 2, "dashboard").close).toBe(false)
  })

  it("offers move-to-window only when asked and lists extension actions last", () => {
    const base = { tab: { id: "t", kind: "attach" }, index: 0, total: 1, t }
    expect(tabMenuItems({ ...base, canPopOut: false }).some((r) => r.id === "move")).toBe(false)
    expect(tabMenuItems({ ...base, canPopOut: true }).some((r) => r.id === "move")).toBe(true)

    registerAction({
      key: "pkg/act",
      pkg: "pkg",
      id: "act",
      label: "Pin",
      options: { targets: ["tab"] },
    })
    expect(actions.size).toBe(1)
    const rows = tabMenuItems({ ...base, canPopOut: false })
    expect(rows.at(-1)).toEqual({ id: "action:pkg/act", label: "Pin" })
    expect(rows.at(-2)).toEqual({ separator: true })
  })
})

describe("the chat with a Gem", () => {
  it("has the head of the Gem and says that it is the chat", async () => {
    await loadView(GemIcon)
    const row = { runtime_id: "g1", saved_name: "s", title: "Opal", is_live: true }
    const tab = { kind: "attach", id: "attach:g1", target: "g1", config_name: "Opal" }
    const conversations = useConversationsStore()
    conversations.rows = [{ ...row, kept_by: { kind: "gem", id: "opal" } }]
    const wrapper = mount(TabItem, { props: { tab } })
    expect(wrapper.findComponent(GemHead).props("tabId")).toBe("gem:opal")
    expect(wrapper.text()).toContain("· chat")
    conversations.rows = [{ ...row, kept_by: null }]
    await flushPromises()
    expect(wrapper.findComponent(GemHead).exists()).toBe(false)
    expect(wrapper.text()).not.toContain("· chat")
  })
})

describe("showNativeMenu", () => {
  it("is unavailable in a browser and runs the handler only for a chosen row", async () => {
    expect(nativeMenuSupported()).toBe(false)
    const picked = vi.fn()
    expect(await showNativeMenu([{ id: "a", label: "A" }], picked)).toBe(false)
    choose("a")
    expect(picked).not.toHaveBeenCalled()

    const invoke = vi.fn(async () => true)
    window.__TAURI_INTERNALS__ = { invoke }
    expect(nativeMenuSupported()).toBe(true)
    expect(await showNativeMenu([{ id: "a", label: "A" }], picked)).toBe(true)
    expect(invoke).toHaveBeenCalledWith("show_context_menu", {
      args: [{ items: [{ id: "a", label: "A" }] }],
    })
    choose("a")
    choose("a")
    expect(picked).toHaveBeenCalledTimes(1)
    expect(picked).toHaveBeenCalledWith("a")
  })

  it("lets a newer menu replace an older one that was dismissed", async () => {
    window.__TAURI_INTERNALS__ = { invoke: vi.fn(async () => true) }
    const first = vi.fn()
    const second = vi.fn()
    await showNativeMenu([{ id: "a", label: "A" }], first)
    await showNativeMenu([{ id: "b", label: "B" }], second)
    choose("b")
    expect(first).not.toHaveBeenCalled()
    expect(second).toHaveBeenCalledWith("b")
  })
})

describe("TabItem in the Tauri shell", () => {
  function mountTab(tab) {
    return mount(TabItem, {
      props: { tab },
      global: { stubs: { TabContextMenu: { template: '<div data-test="web-menu" />' } } },
    })
  }

  it("middle-clicks the session name to close only outside editing and preserves input caret clicks", async () => {
    const wrapper = mountTab({
      id: "saved",
      kind: "session-viewer",
      name: "saved",
      config_name: "Saved",
    })
    try {
      await wrapper.get(".truncate").trigger("mousedown", { button: 1 })
      expect(wrapper.emitted("close")).toHaveLength(1)
      await wrapper.get("button.i-carbon-close").trigger("mousedown", { button: 1 })
      expect(wrapper.emitted("close")).toHaveLength(2)
      await wrapper.get(".truncate").trigger("dblclick")
      await wrapper.get(".truncate").trigger("mousedown", { button: 1 })
      await wrapper.get("input").trigger("mousedown", { button: 1 })
      expect(wrapper.emitted("close")).toHaveLength(2)
      const caretClick = new Event("pointerdown", { bubbles: true, cancelable: true })
      wrapper.get("input").element.dispatchEvent(caretClick)
      expect(caretClick.defaultPrevented).toBe(false)
      const chromeClick = new Event("pointerdown", { bubbles: true, cancelable: true })
      wrapper.get(".group").element.dispatchEvent(chromeClick)
      expect(chromeClick.defaultPrevented).toBe(true)
    } finally {
      wrapper.unmount()
    }
  })

  it("renames only session tabs without dragging, activating or closing, and updates the header and rail", async () => {
    const conversations = useConversationsStore()
    conversations.rows = [
      { id: "c", runtime_id: "sid", saved_name: "saved", config_name: "Config", is_live: true },
    ]
    const projects = useProjectsStore()
    projects.sessions = { p: { rows: [{ name: "saved" }] } }
    const setTitle = vi.spyOn(sessionAPI, "setTitle").mockResolvedValue({ data: {} })
    const wrapper = mountTab({
      id: "attach:sid",
      kind: "attach",
      target: "sid",
      config_name: "Config",
    })
    const Host = defineComponent({
      setup() {
        provideSessionV2(
          createSessionV2({
            instance: ref({ config_name: "Config" }),
            instanceId: ref("sid"),
            chat: {},
          }),
        )
      },
      render: () => h(SessionBar),
    })
    const header = mount(Host)
    const rail = mount(RailItem, { props: { instance: conversations.rows[0], label: "Config" } })
    const savedRail = mount(RailProjectSession, { props: { session: projects.sessions.p.rows[0] } })
    try {
      await wrapper.get(".truncate").trigger("click")
      expect(wrapper.emitted("activate")).toHaveLength(1)
      await wrapper.get(".truncate").trigger("dblclick")
      expect(wrapper.get(".group").attributes("draggable")).toBeUndefined()
      await wrapper.get("input").trigger("click")
      await wrapper.get("input").trigger("mousedown", { button: 1 })
      await wrapper.get(".group").trigger("mousedown", { button: 1 })
      await wrapper.get("button.i-carbon-close").trigger("click")
      expect(wrapper.emitted("activate")).toHaveLength(1)
      expect(wrapper.emitted("close")).toBeUndefined()
      await wrapper.get("input").setValue("Shared title")
      await wrapper.get("input").trigger("keydown", { key: "Enter" })
      expect(wrapper.find("input").exists()).toBe(false)
      await flushPromises()
      expect(setTitle).toHaveBeenCalledExactlyOnceWith("saved", "Shared title")
      expect(wrapper.text()).toContain("Shared title")
      expect(header.text()).toContain("Shared title")
      expect(rail.text()).toContain("Shared title")
      await wrapper.setProps({ tab: { id: "saved", kind: "session-viewer", name: "saved" } })
      await wrapper.get(".truncate").trigger("dblclick")
      expect(wrapper.find("input").exists()).toBe(true)
      await wrapper.get("input").trigger("keydown", { key: "Escape" })
      await savedRail.get(".text-warm-700").trigger("dblclick")
      await savedRail.get("input").setValue("Rail title")
      await savedRail.get("input").trigger("keydown", { key: "Enter" })
      await flushPromises()
      expect(wrapper.text()).toContain("Rail title")
      expect(header.text()).toContain("Rail title")
      expect(rail.text()).toContain("Rail title")
      await wrapper.setProps({
        tab: { id: "unknown", kind: "attach", target: "unknown", config_name: "Unnamed" },
      })
      await wrapper.get(".truncate").trigger("dblclick")
      expect(wrapper.find("input").exists()).toBe(false)
      expect(wrapper.text()).toContain("Unnamed")
      await wrapper.setProps({
        tab: { id: "inspector:sid", kind: "inspector", target: "sid", config_name: "Config" },
      })
      await wrapper.get(".truncate").trigger("dblclick")
      expect(wrapper.get("input").element.value).toBe("Rail title")
      await wrapper.get("input").trigger("keydown", { key: "Escape" })
      await wrapper.setProps({ tab: { id: "settings", kind: "settings" } })
      await wrapper.get(".truncate").trigger("dblclick")
      expect(wrapper.find("input").exists()).toBe(false)
    } finally {
      wrapper.unmount()
      header.unmount()
      rail.unmount()
      savedRail.unmount()
      setTitle.mockRestore()
    }
  })

  it("shows the system menu and runs the chosen command", async () => {
    const invoke = vi.fn(async () => true)
    window.__TAURI_INTERNALS__ = { invoke }
    const tabs = useTabsStore()
    tabs.openTab({ kind: "settings", id: "settings" })
    tabs.openTab({ kind: "catalog", id: "catalog" })
    const wrapper = mountTab({ kind: "catalog", id: "catalog" })

    await wrapper.get(".group").trigger("contextmenu")
    await flushPromises()
    expect(wrapper.html()).not.toContain("web-menu")
    const [, payload] = invoke.mock.calls.find(([name]) => name === "show_context_menu")
    expect(payload.args[0].items.map((row) => row.id).filter(Boolean)).toContain("close-others")

    choose("close-others")
    expect(tabs.byId.settings).toBeUndefined()
    expect(tabs.byId.catalog).toBeTruthy()
  })

  it("keeps the in-page menu in a browser and when the shell shows nothing", async () => {
    const browser = mountTab({ kind: "catalog", id: "catalog" })
    await browser.get(".group").trigger("contextmenu")
    await flushPromises()
    expect(browser.html()).toContain("web-menu")

    window.__TAURI_INTERNALS__ = { invoke: vi.fn(async () => false) }
    const refused = mountTab({ kind: "catalog", id: "catalog" })
    await refused.get(".group").trigger("contextmenu")
    await flushPromises()
    expect(refused.html()).toContain("web-menu")
  })
})
