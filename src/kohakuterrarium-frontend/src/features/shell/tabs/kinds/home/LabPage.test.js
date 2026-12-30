import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest"

const statsAPI = vi.hoisted(() => ({ diskUsage: vi.fn(), metrics: vi.fn() }))
const sessionApi = vi.hoisted(() => ({
  list: vi.fn(),
  stopActive: vi.fn(async () => ({})),
  getRestoreState: vi.fn(async () => ({ running: false, rows: [], outcomes: [] })),
  getExchanges: vi.fn(),
}))
const messages = vi.hoisted(() => ({ confirm: vi.fn(), error: vi.fn() }))
const observed = vi.hoisted(() => ({ size: { width: 1000, height: 700 } }))
vi.mock("@/platform/api/api", () => ({
  // What this user has seen of the lessons on the pages.
  default: {
    get: async (url) => {
      if (url !== "/lessons") throw new Error("not here")
      return { data: { new: false, way: "", seen: [] } }
    },
  },
  runtimeGraphAPI: { snapshot: vi.fn(() => new Promise(() => {})) },
  statsAPI,
  sessionAPI: sessionApi,
}))
vi.mock("element-plus", () => ({
  ElMessage: { error: messages.error, success: vi.fn() },
  ElMessageBox: { confirm: messages.confirm },
}))
vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({
    t: (k, p) => (p ? `${k}:${JSON.stringify(p)}` : k),
    locale: { value: "en" },
  }),
}))
vi.mock("@/features/graph/GraphSurface.vue", async () => ({
  default: {
    name: "GraphSurface",
    props: ["storeKey", "sessionId", "lockSession"],
    components: {
      GraphContextMenu: (await import("@/design/menu/GraphContextMenu.vue")).default,
    },
    data: () => ({ menuOpen: false }),
    template: `<div data-test="graph-surface" :data-session="sessionId" @contextmenu.prevent="menuOpen = true">
      <GraphContextMenu v-if="menuOpen" :x="60" :y="80" :items="[]" @close="menuOpen = false" />
    </div>`,
  },
}))
vi.mock("@/features/newSession/NewSession.vue", () => ({
  default: {
    name: "NewSession",
    props: ["mode", "initialConfig"],
    template: "<div data-test='new-dialog' :data-mode='mode' :data-config='initialConfig' />",
  },
}))

import LabPage from "./LabPage.vue"
import { useRailWidth } from "@/design/split/useRailWidth"
import { GraphSurface } from "@/features/graph/lazyGraphSurface"
import { TILE } from "@/features/lab/model/labSessions"
import { _resetWaitingForTests } from "@/features/waiting/useWaiting"
import { loadFirstScreen } from "@/features/shell/macro/lazyParts"
import { _resetDensityForTests, useDensity } from "@/platform/device/useDensity"
import { useGraphLiveStore } from "@/features/graph/store/live"
import { useClusterStore } from "@/state/machines/cluster"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useTabsStore } from "@/state/tabs/tabs"
import { loadView } from "@/platform/pageVersion/lazyView"

beforeAll(async () => {
  await Promise.all([loadView(GraphSurface), loadFirstScreen()])
  globalThis.ResizeObserver = class {
    constructor(cb) {
      this.cb = cb
    }
    observe() {
      this.cb([{ contentRect: observed.size }])
    }
    disconnect() {}
  }
  globalThis.WebSocket = undefined
})

const creature = (id, extra = {}) => ({
  creature_id: id,
  name: id,
  running: true,
  listen_channels: [],
  send_channels: [],
  ...extra,
})
const graph = (id, name, extra = {}) => ({
  graph_id: id,
  name,
  session_name: `${id}_saved`,
  channels: [{ name: "tasks" }],
  creatures: [
    creature(`${id}-boss`, { is_privileged: true }),
    creature(`${id}-w`, { send_channels: ["tasks"], is_processing: true }),
  ],
  ...extra,
})
const SNAPSHOT = { graphs: [graph("g1", "alpha")] }
const SAVED = [
  {
    name: "saved_ab12",
    terrarium_name: "Research notes",
    config_path: "@kt-biome/terrariums/deep_research",
    config_type: "terrarium",
    agents: ["a", "b"],
    stop_reason: "crash",
  },
  { name: "saved_cd34", config_path: "@kt-biome/creatures/general", agents: ["a"] },
]

const ABOUT = [
  {
    id: "c1",
    runtime_id: "g1",
    saved_name: "g1_saved",
    is_live: true,
    title: "alpha",
    summary: "About g1_saved",
  },
]

/** The rail beside the page, as an icon strip or open. */
function foldRail(folded) {
  localStorage.setItem("kt.rail.collapsed", folded ? "1" : "0")
  mount({ setup: () => (useRailWidth(), () => null) }).unmount()
}

let wrapper
beforeEach(() => {
  setActivePinia(createPinia())
  _resetWaitingForTests()
  vi.clearAllMocks()
  localStorage.clear()
  foldRail(false)
  observed.size = { width: 1000, height: 700 }
  statsAPI.diskUsage.mockResolvedValue({ total_bytes: 2 * 1024 * 1024 })
  statsAPI.metrics.mockResolvedValue({})
  sessionApi.list.mockResolvedValue({ sessions: SAVED, total: 21 })
  sessionApi.getExchanges.mockImplementation(async (name) => ({
    title: "",
    summary: name,
    exchanges: [{ turn: 2, user: "Why is CI red?", reply: "A flaky timeout." }],
  }))
  _resetDensityForTests()
})
afterEach(() => {
  wrapper?.unmount()
  document.documentElement.style.zoom = ""
  vi.restoreAllMocks()
  useDensity().setOverride("auto")
})

async function mountLab(snapshot = SNAPSHOT) {
  const live = useGraphLiveStore()
  const conversations = useConversationsStore()
  conversations.runningKnown = true
  if (!conversations.rows.length) conversations.rows = ABOUT
  wrapper = mount(LabPage, { attachTo: document.body })
  live.snapshot = snapshot
  live.loading = false
  await flushPromises()
  return { live, w: wrapper }
}

describe("LabPage on a desktop", () => {
  it("shows how many work, each running session as a tile with its graph, and the recent sessions with the numbers", async () => {
    const { w } = await mountLab({
      graphs: [
        graph("g1", "alpha", {
          creatures: [...SNAPSHOT.graphs[0].creatures, creature("far", { home_node: "gpu" })],
        }),
      ],
    })
    expect(w.find("[data-test='lab-count-running']").text()).toContain("1")
    expect(w.find("[data-test='lab-count-busy']").text()).toContain("1")
    const tile = w.find("[data-test='lab-tile-g1']")
    expect(tile.find("[data-test='lab-tile-name']").text()).toBe("alpha")
    expect(tile.find("[data-test='lab-tile-text']").text()).toBe("About g1_saved")
    expect(tile.find("[data-test='lab-mini-graph']").exists()).toBe(true)
    expect(tile.find("[data-test='lab-tile-quote']").exists()).toBe(false)
    expect(w.find("[data-test='lab-recent-saved_ab12']").text()).toContain("Research notes")
    expect(w.find("[data-test='lab-recent-status-crashed']").exists()).toBe(true)
    expect(w.get("[data-test='lab-recent-count']").text()).toBe("21")
    expect(w.find("[data-test='lab-empty']").exists()).toBe(false)
    // The rail beside it has the button; collapsed to icons it has not.
    expect(w.find("[data-test='lab-new']").exists()).toBe(false)
    foldRail(true)
    await w.vm.$nextTick()
    expect(w.findAll("[data-test='lab-new']")).toHaveLength(1)
  })

  it("leaves out the session a Gem lives in, running or saved, and holds back until it knows them", async () => {
    const conversations = useConversationsStore()
    const kept_by = { kind: "gem", id: "ruby" }
    const ruby = { name: "ruby_1", agents: ["a"], kept_by }
    sessionApi.list.mockImplementation(async ({ gems = true }) =>
      gems ? { sessions: [...SAVED, ruby], total: 22 } : { sessions: SAVED, total: 21 },
    )
    const { w } = await mountLab({ graphs: [graph("g1", "alpha"), graph("g2", "ruby")] })
    expect(w.find("[data-test='lab-tile-g2']").exists()).toBe(true)
    sessionApi.list.mockClear()
    conversations.rows = [...ABOUT, { id: "c2", runtime_id: "g2", is_live: true, kept_by }]
    await flushPromises()
    expect(sessionApi.list).not.toHaveBeenCalled()
    expect(w.find("[data-test='lab-tile-g1']").exists()).toBe(true)
    expect(w.find("[data-test='lab-tile-g2']").exists()).toBe(false)
    expect(w.find("[data-test='lab-count-running']").text()).toContain("1")
    expect(w.find("[data-test='lab-recent-saved_ab12']").exists()).toBe(true)
    expect(w.find("[data-test='lab-recent-ruby_1']").exists()).toBe(false)
    expect(w.get("[data-test='lab-recent-count']").text()).toBe("21")
    conversations.rows = [...conversations.rows, { id: "c3", runtime_id: "g3", is_live: true }]
    await flushPromises()
    expect(sessionApi.list).toHaveBeenCalledTimes(1)
    conversations.runningKnown = false
    await flushPromises()
    expect(w.find("[data-test='lab-tile-g1']").exists()).toBe(false)
    expect(w.find("[data-test='lab-empty']").exists()).toBe(false)
  })

  it("shows every graph however many sessions run, until the user turns the previews off, and remembers that", async () => {
    const fleet = (n) => ({ graphs: Array.from({ length: n }, (_, i) => graph(`g${i}`, `s${i}`)) })
    observed.size = { width: 3 * TILE.minWidth + 2 * TILE.gap, height: 300 }
    const { w, live } = await mountLab(fleet(1))
    const count = (test) => w.findAll(`[data-test='${test}']`).length
    for (const n of [1, 11, 40]) {
      live.snapshot = fleet(n)
      await flushPromises()
      expect([count("lab-tile-graph"), count("lab-mini-graph")]).toEqual([n, n])
    }
    const button = w.get("[data-test='lab-previews']")
    expect(button.attributes("aria-pressed")).toBe("true")
    await button.trigger("click")
    expect([count("lab-tile-graph"), count("lab-tile-summary")]).toEqual([0, 40])
    w.unmount()
    const again = await mountLab(fleet(2))
    expect(again.w.findAll("[data-test='lab-tile-graph']")).toHaveLength(0)
    await again.w.get("[data-test='lab-previews']").trigger("click")
    expect(again.w.findAll("[data-test='lab-tile-graph']")).toHaveLength(2)
  })

  it("looks inside a session in place, switches with the chip strip, and comes back with ← or Esc", async () => {
    const { w } = await mountLab({ graphs: [graph("g1", "alpha"), graph("g2", "beta")] })
    await w.find("[data-test='lab-tile-g1']").trigger("click")
    expect(
      w.find("[data-test='lab-focus'] [data-test='graph-surface']").attributes("data-session"),
    ).toBe("g1")
    await w.find("[data-test='lab-focus-chip-g2']").trigger("click")
    expect(w.find("[data-test='graph-surface']").attributes("data-session")).toBe("g2")
    await w.find("[data-test='lab-back']").trigger("click")
    expect(w.find("[data-test='lab-focus']").exists()).toBe(false)
    await w.find("[data-test='lab-tile-g1'] [data-test='lab-tile-look']").trigger("click")
    await w.get("[data-test='graph-surface']").trigger("contextmenu")
    const escape = new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true })
    document.querySelector("[role='menu']").dispatchEvent(escape)
    await flushPromises()
    expect(escape.defaultPrevented).toBe(true)
    expect(document.querySelector("[role='menu']")).toBeNull()
    expect(w.find("[data-test='lab-focus']").exists()).toBe(true)
    const input = document.createElement("input")
    document.body.appendChild(input)
    input.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))
    await flushPromises()
    expect(w.find("[data-test='lab-focus']").exists()).toBe(true)
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }))
    await flushPromises()
    expect(w.find("[data-test='lab-focus']").exists()).toBe(false)
    input.remove()
  })

  it("returns from a session that ends while looked at, to the empty bench with quick starts", async () => {
    const { w, live } = await mountLab()
    await w.find("[data-test='lab-tile-g1']").trigger("click")
    live.snapshot = { graphs: [] }
    await flushPromises()
    expect(w.find("[data-test='lab-focus']").exists()).toBe(false)
    expect(w.find("[data-test='lab-empty']").exists()).toBe(true)
    expect(w.find("[data-test='lab-counts']").text()).toBe("lab.nothingRunning")
    await w.find("[data-test='lab-quick-deep_research']").trigger("click")
    const dialog = w.find("[data-test='new-dialog']")
    expect(dialog.attributes("data-mode")).toBe("terrarium")
    expect(dialog.attributes("data-config")).toBe("@kt-biome/terrariums/deep_research")
  })

  it("opens chat and inspector from the focus bar, and a blank New session from the header", async () => {
    const tabs = useTabsStore()
    const openSurface = vi.spyOn(tabs, "openSurface").mockResolvedValue()
    const { w } = await mountLab()
    await w.find("[data-test='lab-tile-open']").trigger("click")
    expect(openSurface).toHaveBeenCalledWith("g1", "chat", { config_name: "alpha" })
    expect(w.find("[data-test='lab-focus']").exists()).toBe(false)
    openSurface.mockClear()
    await w.find("[data-test='lab-tile-g1']").trigger("click")
    await w.find("[data-test='lab-focus-open']").trigger("click")
    expect(openSurface).toHaveBeenCalledWith("g1", "chat", { config_name: "alpha" })
    await w.find("[data-test='lab-focus-inspector']").trigger("click")
    expect(openSurface).toHaveBeenCalledWith("g1", "inspector", { config_name: "alpha" })
    foldRail(true)
    await w.vm.$nextTick()
    await w.find("[data-test='lab-new']").trigger("click")
    expect(w.find("[data-test='new-dialog']").attributes("data-mode")).toBe("creature")
    expect(w.find("[data-test='new-dialog']").attributes("data-config")).toBe("")
  })

  it("toggles the graph of every session over the bench and remembers it", async () => {
    const tabs = useTabsStore()
    const openTab = vi.spyOn(tabs, "openTab")
    const { w } = await mountLab()
    await w.find("[data-test='lab-graph-all']").trigger("click")
    expect(
      w.find("[data-test='lab-graph'] [data-test='graph-surface']").attributes("data-session"),
    ).toBeUndefined()
    expect(localStorage.getItem("kt.lab.view")).toBe("graph")
    expect(openTab).not.toHaveBeenCalled()
    await w.find("[data-test='lab-graph-all']").trigger("click")
    expect(w.find("[data-test='lab-graph']").exists()).toBe(false)
    expect(localStorage.getItem("kt.lab.view")).toBe("bench")
  })

  it("offers a session menu from ⋯ and right-click: look inside, open, inspector, and stop, asked about while a creature works", async () => {
    const tabs = useTabsStore()
    const openSurface = vi.spyOn(tabs, "openSurface").mockResolvedValue()
    const { w, live } = await mountLab()
    const menuItem = (label) =>
      [...document.querySelectorAll("[role='menuitem']")].find((b) => b.textContent.includes(label))
    await w.find("[data-test='lab-tile-more']").trigger("click")
    expect(document.querySelector("[role='menu']").textContent).toContain("alpha")
    expect(w.find("[data-test='lab-focus']").exists()).toBe(false)
    menuItem("lab.menu.inspector").click()
    await flushPromises()
    expect(openSurface).toHaveBeenCalledWith("g1", "inspector", { config_name: "alpha" })
    expect(document.querySelector("[role='menu']")).toBeNull()
    await w.find("[data-test='lab-tile-g1']").trigger("contextmenu", { clientX: 40, clientY: 50 })
    menuItem("lab.menu.inside").click()
    await flushPromises()
    expect(w.find("[data-test='graph-surface']").attributes("data-session")).toBe("g1")
    await w.find("[data-test='lab-back']").trigger("click")
    messages.confirm.mockRejectedValueOnce(new Error("cancel"))
    await w.find("[data-test='lab-tile-g1']").trigger("contextmenu", { clientX: 40, clientY: 50 })
    menuItem("graph.action.stopSession").click()
    await vi.waitFor(() => expect(messages.confirm).toHaveBeenCalledOnce(), { timeout: 10_000 })
    await flushPromises()
    expect(sessionApi.stopActive).not.toHaveBeenCalled()
    messages.confirm.mockResolvedValueOnce()
    await w.find("[data-test='lab-tile-g1']").trigger("contextmenu", { clientX: 40, clientY: 50 })
    menuItem("graph.action.stopSession").click()
    await vi.waitFor(() => expect(sessionApi.stopActive).toHaveBeenCalledWith("g1"))
    await flushPromises()

    messages.confirm.mockClear()
    sessionApi.stopActive.mockClear()
    live.snapshot = { graphs: [graph("g1", "alpha", { creatures: [creature("rests")] })] }
    await flushPromises()
    await w.find("[data-test='lab-tile-g1']").trigger("contextmenu", { clientX: 40, clientY: 50 })
    menuItem("graph.action.stopSession").click()
    await flushPromises()
    expect(messages.confirm).not.toHaveBeenCalled()
    expect(sessionApi.stopActive).toHaveBeenCalledWith("g1")
  })

  it("moves message dots while a channel carries messages", async () => {
    const { w, live } = await mountLab()
    expect(w.find("[data-test='lab-tile-g1'] circle").exists()).toBe(false)
    live.handleEvent({
      type: "channel_message",
      graph_id: "g1",
      channel: "tasks",
      sender: "w",
      content_preview: "done",
    })
    await flushPromises()
    expect(w.find("[data-test='lab-tile-g1'] circle").exists()).toBe(true)
  })

  it("tells of a tile what it is about, when it rested, who asks and what failed, and leads there", async () => {
    const tabs = useTabsStore()
    const conversations = useConversationsStore()
    const rest = (c) => ({ ...c, is_processing: false })
    const working = graph("g1", "alpha")
    const resting = { ...working, creatures: working.creatures.map(rest) }
    const question = { creature: "g1-w", id: "q", text: "Send it?", wait: false, asked_at: 1 }
    conversations.rows = [
      { ...ABOUT[0], last_active: "2026-05-12T08:00:00Z", waiting: [], questions: [question] },
    ]
    const { w, live } = await mountLab({
      graphs: [working, graph("g2", "beta", { session_name: "" })],
    })
    const tile = w.find("[data-test='lab-tile-g1']")
    expect(tile.find("[data-test='lab-tile-text']").text()).toBe("About g1_saved")
    expect(tile.find("[data-test='waiting-line']").text()).toContain("Send it?")
    expect(tile.find("[data-test='lab-tile-when']").exists()).toBe(false)
    expect(tile.find("[data-test='lab-tile-failed']").exists()).toBe(false)
    expect(w.find("[data-test='lab-tile-g2'] [data-test='lab-tile-summary']").text()).toBe(
      "lab.session.noSummary",
    )
    const [boss, worker] = resting.creatures
    const failed = { ...worker, turn: { state: "failed" } }
    live.snapshot = { graphs: [{ ...resting, creatures: [boss, failed] }] }
    await flushPromises()
    expect(tile.find("[data-test='lab-tile-when']").text()).not.toBe("")
    await tile.find("[data-test='lab-tile-failed']").trigger("click")
    expect(tabs.activeId).toBe("attach:g1")
    expect(tabs.wantedChats.g1).toBeTruthy()
  })

  it("quotes a tile's latest messages only behind its chevron, without looking inside", async () => {
    const { w } = await mountLab({
      graphs: [graph("g1", "alpha"), graph("g2", "beta", { session_name: "" })],
    })
    const tile = w.find("[data-test='lab-tile-g1']")
    expect(tile.text()).not.toContain("Why is CI red?")
    expect(w.find("[data-test='lab-tile-g2'] [data-test='lab-tile-expand']").exists()).toBe(false)
    await tile.find("[data-test='lab-tile-expand']").trigger("click")
    await flushPromises()
    expect(sessionApi.getExchanges).toHaveBeenCalledWith("g1_saved", 2)
    const quote = tile.find("[data-test='lab-tile-quote']")
    expect(quote.text()).toContain("Why is CI red?")
    expect(quote.text()).toContain("A flaky timeout.")
    expect(tile.find("[data-test='lab-tile-expand']").attributes("aria-expanded")).toBe("true")
    expect(w.find("[data-test='lab-focus']").exists()).toBe(false)
    await quote.trigger("click")
    expect(w.find("[data-test='lab-focus']").exists()).toBe(false)
    await tile.find("[data-test='lab-tile-expand']").trigger("click")
    expect(tile.find("[data-test='lab-tile-quote']").exists()).toBe(false)
  })

  it("leads recent rows with the name the user gave and their summary below", async () => {
    sessionApi.list.mockResolvedValue({
      total: 1,
      sessions: [{ name: "s_1", title: "Nightly", summary: "Triaging the CI timeout" }],
    })
    const { w } = await mountLab()
    const row = w.find("[data-test='lab-recent-s_1']")
    expect(row.find("[data-test='lab-recent-headline']").text()).toBe("Nightly")
    expect(row.find("[data-test='lab-recent-asked']").text()).toBe("Triaging the CI timeout")
  })

  it("lists a session no more among the recent ones once it runs", async () => {
    sessionApi.list.mockResolvedValue({
      total: 1,
      sessions: [{ name: "s_1", stop_reason: "away" }],
    })
    const { w } = await mountLab()
    const listed = () => w.find("[data-test='lab-recent-s_1']").exists()
    expect(listed()).toBe(true)
    useConversationsStore().rows = [
      { id: "g9", runtime_id: "g9", saved_name: "s_1", is_live: true },
    ]
    await flushPromises()
    expect(listed()).toBe(false)
  })

  it("reads the recent list again while the server still brings a session back", async () => {
    vi.useFakeTimers()
    sessionApi.list.mockResolvedValue({
      total: 1,
      sessions: [{ name: "s_1", stop_reason: "coming" }],
    })
    const { w } = await mountLab()
    expect(w.find("[data-test='lab-recent-status-coming']").exists()).toBe(true)
    sessionApi.list.mockResolvedValue({
      total: 1,
      sessions: [{ name: "s_1", stop_reason: "crash" }],
    })
    await vi.advanceTimersByTimeAsync(15000)
    vi.useRealTimers()
    expect(w.find("[data-test='lab-recent-status-crashed']").exists()).toBe(true)
  })

  it("re-reads the recent list when the running set changes", async () => {
    await mountLab()
    expect(sessionApi.list).toHaveBeenCalledTimes(1)
    useConversationsStore().rows = [...ABOUT, { id: "c2", runtime_id: "g2", is_live: true }]
    await flushPromises()
    expect(sessionApi.list).toHaveBeenCalledTimes(2)
  })

  it("keeps machines that are away on the bench, with or without running sessions", async () => {
    const cluster = useClusterStore()
    cluster.away = [
      { nodeId: "desk", since: 1000, sessions: ["saved_ab12"] },
      { nodeId: "attic", since: null, sessions: [] },
    ]
    const { w, live } = await mountLab()
    await vi.dynamicImportSettled()
    await flushPromises()
    expect(w.find("[data-test='lab-away-desk']").text()).toContain("machine.sinceShort")
    expect(w.find("[data-test='lab-away-attic']").text()).toContain("machine.noSessions")
    live.snapshot = { graphs: [] }
    await flushPromises()
    await w.find("[data-test='lab-away-session-saved_ab12']").trigger("click")
    expect(useTabsStore().activeTab).toMatchObject({ kind: "attach", target: "saved_ab12" })
    cluster.away = []
    await flushPromises()
    expect(w.find("[data-test='lab-away']").exists()).toBe(false)
  })
})

describe("LabPage on a phone", () => {
  // The first load compiles the touch pages, which takes long on a busy machine.
  beforeEach(async () => {
    useDensity().setOverride("compact")
    await loadFirstScreen()
  }, 60_000)

  it("lists running and recent sessions as rows with one New session bar", async () => {
    const { w } = await mountLab()
    expect(w.find("[data-test='lab']").exists()).toBe(false)
    const row = w.find("[data-test='lab-session-g1']")
    expect(row.find("[data-test='lab-headline']").text()).toBe("alpha")
    expect(row.find("[data-test='lab-about']").text()).toBe("About g1_saved")
    expect(w.find("[data-test='lab-saved-saved_ab12']").text()).toContain("Research notes")
    await w.find("[data-test='lab-new']").trigger("click")
    expect(w.find("[data-test='new-dialog']").exists()).toBe(true)
    w.unmount()
    const quiet = await mountLab({ graphs: [graph("g3", "gamma")] })
    const bare = quiet.w.find("[data-test='lab-session-g3']")
    expect(bare.find("[data-test='lab-headline']").text()).toBe("gamma")
  })

  it("shows no session before the server said who waits, so that no row moves under a finger", async () => {
    const { w } = await mountLab()
    const conversations = useConversationsStore()
    conversations.rows = []
    conversations.runningKnown = false
    await flushPromises()
    expect(w.find("[data-test='lab-loading']").exists()).toBe(true)
    expect(w.find("[data-test='lab-session-g1']").exists()).toBe(false)
    conversations.runningKnown = true
    await flushPromises()
    expect(w.find("[data-test='lab-loading']").exists()).toBe(false)
    expect(w.find("[data-test='lab-session-g1']").exists()).toBe(true)
  })

  it("lists the running sessions before their graph is there, and the same rows after", async () => {
    const { live, w } = await mountLab(null)
    const conversations = useConversationsStore()
    const creatures = [{ creature_id: "c", name: "boss", running: true }]
    conversations.rows = ["g1", "g2"].map((id) => ({
      ...ABOUT[0],
      ...{ id, runtime_id: id, saved_name: `${id}_saved`, title: id, creatures },
    }))
    await flushPromises()
    const rows = () => w.findAll("[data-test^='lab-session-g']").map((row) => row.attributes())
    const before = rows().map((row) => row["data-test"])
    expect(before.sort()).toEqual(["lab-session-g1", "lab-session-g2"])
    live.snapshot = { graphs: [graph("g1", "alpha"), graph("g2", "beta")] }
    await flushPromises()
    expect(
      rows()
        .map((row) => row["data-test"])
        .sort(),
    ).toEqual(before)
  })

  it("says that a session waits, else what is being done, that it failed, or that it asked", async () => {
    const conversations = useConversationsStore()
    const turn = { state: "running", creature: "g1-boss", job: "bash" }
    conversations.rows = [
      { id: "c", saved_name: "g1_saved", runtime_id: "g1", is_live: true, waiting: [], turn },
    ]
    const { w } = await mountLab()
    const row = () => w.find("[data-test='lab-session-g1']")
    expect(row().find("[data-test='lab-doing']").text()).toContain("bash")
    expect(row().find("[data-test='lab-waits']").exists()).toBe(false)
    conversations.rows = [{ ...conversations.rows[0], waiting: ["g1-boss"] }]
    await flushPromises()
    expect(row().find("[data-test='lab-waits']").exists()).toBe(true)
    const asks = [
      { creature: "g1-boss", tool: "bash", subagent: "", text: "rm -rf build", count: 3 },
    ]
    conversations.rows = [{ ...conversations.rows[0], asks }]
    await flushPromises()
    const heading = w.findAll("h2").find((h) => h.text().startsWith("touch.lab.waiting"))
    expect(heading.text()).toBe("touch.lab.waiting3")
    expect(row().find("[data-test='lab-doing']").exists()).toBe(false)
    const question = { creature: "g1-boss", id: "q", text: "Send it?", wait: false }
    const rested = { ...conversations.rows[0], waiting: [], asks: [], questions: [question] }
    const ended_at = "2026-05-12T08:00:00Z"
    conversations.rows = [{ ...rested, turn: { state: "failed", ended_at } }]
    await flushPromises()
    expect(row().find("[data-test='lab-failed']").text()).toContain("touch.lab.failed · ")
    conversations.rows = [{ ...rested, turn: { state: "idle", ended_at } }]
    await flushPromises()
    expect(row().find("[data-test='lab-asked']").exists()).toBe(true)
    expect(row().find("[data-test='lab-waits']").exists()).toBe(false)
  })

  it("opens a session's chat from its row, and its details from a held row", async () => {
    const tabs = useTabsStore()
    const openSurface = vi.spyOn(tabs, "openSurface").mockResolvedValue()
    const { w } = await mountLab()
    const row = w.find("[data-test='lab-session-g1']")
    await row.trigger("click")
    expect(openSurface).toHaveBeenCalledWith("g1", "chat", { config_name: "alpha" })
    openSurface.mockClear()
    await row.trigger("pointerdown")
    await row.trigger("contextmenu")
    await row.trigger("click")
    expect(openSurface).not.toHaveBeenCalled()
    const sheet = document.querySelector("[data-test='lab-session-sheet']")
    expect(sheet.textContent).toContain("About g1_saved")
    expect(sheet.textContent).not.toContain("Why is CI red?")
    sheet.querySelector("[data-test='lab-sheet-quote']").click()
    await flushPromises()
    expect(sheet.textContent).toContain("Why is CI red?")
    sheet.querySelector("[data-test='lab-sheet-open']").click()
    expect(openSurface).toHaveBeenCalledWith("g1", "chat", { config_name: "alpha" })
  })

  it("resumes a recent session from its row button and views it from the row", async () => {
    const tabs = useTabsStore()
    const createSession = vi.spyOn(tabs, "createSession").mockResolvedValue("graph_9")
    const openTab = vi.spyOn(tabs, "openTab")
    const { w } = await mountLab()
    const row = w.find("[data-test='lab-saved-saved_ab12']")
    await row.find("[data-test='lab-resume']").trigger("click")
    await flushPromises()
    expect(createSession).toHaveBeenCalledWith(
      expect.objectContaining({ kind: "resume", sessionName: "saved_ab12", attachMode: "chat" }),
    )
    await row.find("button").trigger("click")
    expect(openTab).toHaveBeenCalledWith(expect.objectContaining({ id: "session:saved_ab12" }))
  })

  it("does not list a session that runs a second time under the recent ones", async () => {
    useConversationsStore().rows = [
      { id: "c", saved_name: "saved_ab12", runtime_id: "g_live", is_live: true },
    ]
    const { w } = await mountLab()
    expect(w.find("[data-test='lab-saved-saved_ab12']").exists()).toBe(false)
    expect(w.text()).toContain("lab.recent")
    useConversationsStore().rows = ["saved_ab12", "saved_cd34"].map((saved_name) => ({
      id: saved_name,
      saved_name,
      runtime_id: `g_${saved_name}`,
      is_live: true,
    }))
    await flushPromises()
    expect(w.text()).not.toContain("lab.recent")
  })

  it("shows a machine that is away with its sessions, and opens one by a tap", async () => {
    const away = [{ nodeId: "desk", since: 1000, sessions: ["saved_ab12"] }]
    useClusterStore().$patch({ mode: "lab-host", away })
    const { w } = await mountLab()
    expect(w.find("[data-test='lab-away-desk']").text()).toContain("machine.sinceShort")
    expect(w.find("[data-test='lab-saved-saved_ab12']").exists()).toBe(false)
    expect(w.find("[data-test='lab-saved-saved_cd34']").exists()).toBe(true)
    const row = w.find("[data-test='lab-away-session-saved_ab12']")
    expect(row.text()).toContain("Research notes")
    away[0].sessions.push("saved_cd34")
    useClusterStore().$patch({ away: [...away] })
    await flushPromises()
    expect(w.find("[data-test='lab-saved-saved_cd34']").exists()).toBe(false)
    expect(w.text()).not.toContain("sessions.noSaved")
    await row.trigger("click")
    expect(useTabsStore().activeTab).toMatchObject({ kind: "attach", target: "saved_ab12" })
  })
})
