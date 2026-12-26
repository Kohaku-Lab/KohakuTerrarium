import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest"
import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { createRouter, createMemoryHistory } from "vue-router"

vi.mock("@/platform/api/api", () => ({
  attachAPI: { getCreaturePolicies: vi.fn(), getSessionPolicies: vi.fn() },
  sessionAPI: {
    list: vi.fn().mockResolvedValue({ sessions: [], total: 0 }),
    listActive: vi.fn().mockResolvedValue([]),
    listOpen: vi.fn().mockResolvedValue([]),
  },
  projectsAPI: {
    getSessionOrder: vi.fn().mockResolvedValue({ order: [] }),
    list: vi.fn().mockResolvedValue({ projects: [] }),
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

vi.mock("@/features/studio/app/StudioApp.vue", () => ({
  __esModule: true,
  default: { template: "<div data-test='studio-app-stub' />" },
}))
vi.mock("@/features/studio/app/rail/StudioRailNav.vue", () => ({
  __esModule: true,
  default: { template: "<div data-test='studio-rail-stub' />" },
}))

import MacroShell from "./MacroShell.vue"
import RailPane from "@/features/shell/rail/RailPane.vue"
import { loadFirstScreen } from "@/features/shell/macro/lazyParts"
import TabGroupContainer from "@/features/shell/tabs/strip/TabGroupContainer.vue"
import { useTabsStore } from "@/state/tabs/tabs"
import { sessionAPI } from "@/platform/api/api"
import { tabKinds, railGroups } from "@/state/tabs/tabKindRegistry"
import { _resetAppModeForTests } from "@/state/tabs/useAppMode"

enableAutoUnmount(afterEach)
beforeAll(loadFirstScreen, 60_000)

let storage

beforeEach(() => {
  vi.clearAllMocks()
  sessionAPI.listActive.mockResolvedValue([])
  sessionAPI.listOpen.mockResolvedValue([])
  storage = new Map()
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

describe("MacroShell — Studio mode", () => {
  it("swaps the tabs for the Studio app and the rail for its navigator, and Settings returns to Terrarium", async () => {
    storage.set("kt.appMode", "studio")
    const { _resetAppModeForTests, useAppMode } = await import("@/state/tabs/useAppMode")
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
  it("shows the touch shell without a rail on a phone", async () => {
    // Narrow viewport BEFORE the composable initializes.
    window.innerWidth = 600
    const { _resetDensityForTests } = await import("@/platform/device/useDensity")
    _resetDensityForTests()
    await loadFirstScreen()

    const router = makeRouter()
    const wrapper = mount(MacroShell, {
      global: { plugins: [router] },
    })
    await router.isReady()
    await flushPromises()
    expect(wrapper.findComponent(RailPane).exists()).toBe(false)
    expect(wrapper.find('[data-test="touch-nav"]').exists()).toBe(true)

    // Restore for downstream tests.
    window.innerWidth = 1024
    _resetDensityForTests()
  })
})
