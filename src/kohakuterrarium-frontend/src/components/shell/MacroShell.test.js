import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { createRouter, createMemoryHistory } from "vue-router"

vi.mock("@/utils/api", () => ({
  attachAPI: { getCreaturePolicies: vi.fn(), getSessionPolicies: vi.fn() },
  sessionAPI: {
    list: vi.fn().mockResolvedValue({ sessions: [], total: 0 }),
    listActive: vi.fn().mockResolvedValue([]),
    listOpen: vi.fn().mockResolvedValue([]),
  },
  projectsAPI: {
    getSessionOrder: vi.fn().mockResolvedValue({ order: [] }),
    list: vi
      .fn()
      .mockResolvedValue({ projects: [{ id: "work", name: "Work", path: "/work", exists: true }] }),
  },
  runtimeGraphAPI: { snapshot: vi.fn().mockResolvedValue({ graphs: [] }) },
  configAPI: { listCreatures: vi.fn(), listTerrariums: vi.fn(), getServerInfo: vi.fn() },
  settingsAPI: {
    getBackends: vi.fn().mockResolvedValue([]),
    listMCP: vi.fn().mockResolvedValue([]),
    getUIPrefs: vi.fn().mockResolvedValue({ values: {} }),
  },
  statsAPI: {
    diskUsage: vi.fn().mockResolvedValue({ count: 0, total_bytes: 0 }),
    metrics: vi.fn().mockResolvedValue({ rates: { llm: [], error: [] }, histograms: {} }),
    sessionStats: vi.fn().mockResolvedValue({ by_recency: { "1d": 0 } }),
  },
  terrariumAPI: { list: vi.fn().mockResolvedValue([]) },
  agentAPI: { list: vi.fn().mockResolvedValue([]) },
  nodesAPI: {
    list: vi.fn().mockResolvedValue({ nodes: [] }),
    status: vi.fn(),
    deployCreature: vi.fn(),
  },
}))

vi.mock("@/components/studio/app/StudioApp.vue", () => ({
  __esModule: true,
  default: { template: "<div data-test='studio-app-stub' />" },
}))
vi.mock("@/components/studio/app/rail/StudioRailNav.vue", () => ({
  __esModule: true,
  default: { template: "<div data-test='studio-rail-stub' />" },
}))

import CompactHeader from "./CompactHeader.vue"
import MacroShell from "./MacroShell.vue"
import RailItem from "./RailItem.vue"
import RailPane from "./RailPane.vue"
import TabGroupContainer from "./TabGroupContainer.vue"
import { useTabsStore } from "@/stores/tabs"
import { useConversationsStore } from "@/stores/conversations"
import { sessionAPI } from "@/utils/api"
import { tabKinds, inspectorInnerTabs, railGroups } from "@/stores/tabKindRegistry"
import { _resetAppModeForTests } from "@/components/shell/rail/useAppMode"

enableAutoUnmount(afterEach)

let storage

beforeEach(() => {
  vi.clearAllMocks()
  sessionAPI.listActive.mockResolvedValue([])
  sessionAPI.listOpen.mockResolvedValue([])
  sessionAPI.list.mockImplementation(async ({ project } = {}) => ({
    sessions:
      project === "work" ? [{ name: "graph-1", title: "swe-graph", type: "terrarium" }] : [],
  }))
  storage = new Map([["kt.rail.projects.expanded", '["work"]']])
  vi.stubGlobal("localStorage", {
    getItem: (k) => (storage.has(k) ? storage.get(k) : null),
    setItem: (k, v) => storage.set(k, String(v)),
    removeItem: (k) => storage.delete(k),
    clear: () => storage.clear(),
    get length() {
      return storage.size
    },
    key: (i) => Array.from(storage.keys())[i] ?? null,
  })
  setActivePinia(createPinia())
  _resetAppModeForTests()
  tabKinds.clear()
  inspectorInnerTabs.clear()
  railGroups.clear()
})

afterEach(() => {
  vi.unstubAllGlobals()
})

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/", component: { template: "<div />" } }],
  })
}

describe("MacroShell — render", () => {
  it("mounts and shows the rail + tab strip + content", async () => {
    const router = makeRouter()
    const wrapper = mount(MacroShell, {
      global: { plugins: [router] },
    })
    await router.isReady()
    // Rail brand
    expect(wrapper.text()).toContain("Kohaku")
    expect(wrapper.text()).toContain("Terrarium")
    // Quick group entries
    expect(wrapper.text()).toContain("History")
    expect(wrapper.text()).toContain("Library")
    expect(wrapper.text()).not.toContain("Extensions")
    expect(wrapper.text()).toContain("Studio")
    expect(wrapper.text()).toContain("Settings")
    expect(wrapper.findComponent(RailPane).exists()).toBe(true)
    expect(wrapper.text()).not.toContain("Pinned")
  })

  it("opens a default Dashboard tab on mount when none in URL", async () => {
    const router = makeRouter()
    const wrapper = mount(MacroShell, {
      global: { plugins: [router] },
    })
    await router.isReady()
    await wrapper.vm.$nextTick()
    const tabs = useTabsStore()
    // After onMounted, dashboard tab should exist.
    expect(tabs.tabs.some((t) => t.kind === "dashboard")).toBe(true)
  })

  it("renders assigned live and dormant conversations inside their project", async () => {
    const router = makeRouter()
    const conversations = useConversationsStore()
    const rows = [
      {
        id: "agent-1",
        runtime_id: "agent-1",
        is_live: true,
        config_name: "alice",
        project: { id: "work" },
        type: "creature",
        status: "running",
      },
      {
        id: "graph-1",
        runtime_id: null,
        saved_name: "graph-1",
        is_live: false,
        config_name: "swe-graph",
        project: { id: "work" },
        type: "terrarium",
        status: "paused",
      },
    ]
    conversations.rows = rows
    sessionAPI.listOpen.mockResolvedValue(rows)
    const wrapper = mount(MacroShell, {
      global: { plugins: [router] },
    })
    await router.isReady()
    await flushPromises()
    const project = wrapper.get('[data-test="project-work"]')
    expect(project.findAllComponents(RailItem)).toHaveLength(1)
    expect(project.text()).toMatch(/alice.*swe-graph/)
    expect(wrapper.getComponent(RailPane).text()).not.toContain("Nothing running.")
  })
})

describe("MacroShell — Studio mode", () => {
  it("swaps the tabs for the Studio app and the rail for its navigator, and Settings returns to Terrarium", async () => {
    storage.set("kt.appMode", "studio")
    const { _resetAppModeForTests, useAppMode } = await import("@/components/shell/rail/useAppMode")
    _resetAppModeForTests()
    const router = makeRouter()
    const wrapper = mount(MacroShell, { global: { plugins: [router] } })
    await router.isReady()
    await flushPromises()
    expect(wrapper.find("[data-test='studio-app-stub']").exists()).toBe(true)
    expect(wrapper.find("[data-test='studio-rail-stub']").exists()).toBe(true)
    expect(wrapper.getComponent(RailPane).find('[data-test="rail-projects"]').exists()).toBe(false)
    expect(wrapper.findComponent(TabGroupContainer).exists()).toBe(false)
    await wrapper.find("[data-test='rail-settings']").trigger("click")
    await flushPromises()
    expect(useAppMode().appMode.value).toBe("terrarium")
    expect(useTabsStore().activeId).toBe("settings")
    expect(wrapper.find("[data-test='studio-app-stub']").exists()).toBe(false)
    expect(wrapper.findComponent(RailPane).exists()).toBe(true)
  })
})

describe("MacroShell — density branch", () => {
  it("uses the same project rail in the compact drawer without the removed sections", async () => {
    // Narrow viewport BEFORE the composable initializes.
    window.innerWidth = 600
    const { _resetDensityForTests } = await import("@/composables/useDensity")
    _resetDensityForTests()

    const router = makeRouter()
    const wrapper = mount(MacroShell, {
      global: { plugins: [router] },
    })
    await router.isReady()
    await flushPromises()
    expect(wrapper.findComponent(RailPane).exists()).toBe(false)
    await wrapper.getComponent(CompactHeader).get("button").trigger("click")
    await flushPromises()
    const drawerRail = wrapper.getComponent(RailPane)
    expect(drawerRail.find('[data-test="project-work"]').exists()).toBe(true)
    expect(drawerRail.text()).not.toMatch(/Nothing running\.|No project/)

    // Restore for downstream tests.
    window.innerWidth = 1024
    _resetDensityForTests()
  })

  it("renders the regular shell at desktop viewport", async () => {
    window.innerWidth = 1024
    const { _resetDensityForTests } = await import("@/composables/useDensity")
    _resetDensityForTests()

    const router = makeRouter()
    const wrapper = mount(MacroShell, {
      global: { plugins: [router] },
    })
    await router.isReady()
    expect(wrapper.findComponent(RailPane).exists()).toBe(true)
  })
})

describe("MacroShell — surface indicators", () => {
  it("rail [C] click opens an attach tab; second click closes", async () => {
    const router = makeRouter()
    const conversations = useConversationsStore()
    const rows = [
      {
        id: "agent-1",
        runtime_id: "agent-1",
        is_live: true,
        config_name: "alice",
        project: { id: "work" },
        type: "creature",
        status: "running",
      },
    ]
    conversations.rows = rows
    sessionAPI.listOpen.mockResolvedValue(rows)
    const wrapper = mount(MacroShell, {
      global: { plugins: [router] },
    })
    await router.isReady()
    await flushPromises()
    const tabs = useTabsStore()
    const railItem = wrapper.findComponent(RailItem)
    // Find the [C] button (first surface indicator)
    const buttons = railItem.findAll("button")
    const cBtn = buttons.find((b) => b.text() === "C")
    expect(cBtn).toBeDefined()
    expect(cBtn.attributes("title")).toBe("Open chat")
    await cBtn.trigger("click")
    expect(tabs.surfaceTabsForTarget("agent-1").chat).toBeDefined()
    await cBtn.trigger("click")
    expect(tabs.surfaceTabsForTarget("agent-1").chat).toBeUndefined()
  })

  it("rail [I] click opens an inspector tab", async () => {
    const router = makeRouter()
    const conversations = useConversationsStore()
    const rows = [
      {
        id: "agent-1",
        runtime_id: "agent-1",
        is_live: true,
        config_name: "alice",
        project: { id: "work" },
        type: "creature",
        status: "running",
      },
    ]
    conversations.rows = rows
    sessionAPI.listOpen.mockResolvedValue(rows)
    const wrapper = mount(MacroShell, {
      global: { plugins: [router] },
    })
    await router.isReady()
    await flushPromises()
    const tabs = useTabsStore()
    const railItem = wrapper.findComponent(RailItem)
    const iBtn = railItem.findAll("button").find((b) => b.text() === "I")
    expect(iBtn).toBeDefined()
    await iBtn.trigger("click")
    expect(tabs.surfaceTabsForTarget("agent-1").inspector).toBeDefined()
  })

  it("does not render unassigned dormant conversations in the rail", async () => {
    const router = makeRouter()
    const conversations = useConversationsStore()
    const rows = [
      {
        id: "saved-one",
        runtime_id: null,
        saved_name: "saved-one",
        is_live: false,
        config_name: "Pvpn",
        type: "terrarium",
        status: "paused",
      },
    ]
    conversations.rows = rows
    sessionAPI.listOpen.mockResolvedValue(rows)
    const tabs = useTabsStore()
    const createSession = vi.spyOn(tabs, "createSession").mockResolvedValue("runtime-one")

    const wrapper = mount(MacroShell, {
      global: { plugins: [router] },
    })
    await router.isReady()
    await flushPromises()

    expect(createSession).not.toHaveBeenCalled()
    expect(wrapper.findComponent(RailItem).exists()).toBe(false)
    expect(wrapper.text()).not.toContain("Pvpn")
  })
})
