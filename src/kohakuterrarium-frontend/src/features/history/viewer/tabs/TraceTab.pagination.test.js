import { flushPromises, mount, shallowMount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { reactive } from "vue"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const state = vi.hoisted(() => ({
  detail: null,
  rollup: null,
  timeline: null,
  router: { replace: vi.fn() },
  route: null,
}))

vi.mock("@tanstack/vue-virtual", async () => {
  const { ref } = await import("vue")
  return {
    useVirtualizer: (options) =>
      ref({
        getVirtualItems: () =>
          Array.from({ length: options.value.count }, (_, index) => ({
            index,
            key: options.value.getItemKey(index),
            start: index * 46,
          })),
        getTotalSize: () => 0,
        measureElement: vi.fn(),
        measure: vi.fn(),
        scrollToIndex: vi.fn(),
      }),
  }
})

vi.mock("vue-router", () => ({
  useRoute: () => state.route,
  useRouter: () => state.router,
}))

vi.mock("@/platform/api/api", () => ({
  sessionAPI: {
    getHistoryIndex: vi.fn(),
    getTree: vi.fn(),
    getSummary: vi.fn(),
    getTurns: vi.fn(),
    getTimeline: vi.fn(),
    getEvents: vi.fn(),
  },
}))
vi.mock("@/platform/ws/wsUrl", () => ({
  openSocket: (path) => new WebSocket(`ws://localhost${path}`),
}))
vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({ t: (key, values) => (values?.s ? `${values.s} s` : key) }),
}))

import TraceTab from "./TraceTab.vue"
import TraceEventDetail from "@/features/history/viewer/trace/TraceEventDetail.vue"
import TraceTimeline from "@/features/history/viewer/trace/TraceTimeline.vue"
import SubagentConversationPanel from "@/features/chat/subagent/SubagentConversationPanel.vue"
import TraceFilters from "@/features/history/viewer/trace/TraceFilters.vue"
import TraceTurnGroup from "@/features/history/viewer/trace/TraceTurnGroup.vue"
import CostTab from "./CostTab.vue"
import { readOn } from "@/state/sessions/saved/followed"
import { useSessionDetailStore } from "@/state/sessions/saved/sessionDetail"
import { useTurnRollupStore } from "@/features/history/viewer/turnRollup"
import { useTraceTimelineStore } from "@/features/history/store/traceTimeline"
import { sessionAPI } from "@/platform/api/api"

function deferred() {
  let resolve, reject
  const promise = new Promise((done, fail) => {
    resolve = done
    reject = fail
  })
  return { promise, resolve, reject }
}

class Socket {
  static instances = []
  constructor(url) {
    this.url = url
    Socket.instances.push(this)
  }
  close() {}
  event(event) {
    this.onmessage?.({
      data: JSON.stringify({ type: "event", key: String(event.event_id), event }),
    })
  }
}

const wrappers = []
function mountTrace(scope = null) {
  const wrapper = shallowMount(TraceTab, {
    global: {
      provide: { "kt:scope": scope },
      stubs: { "el-drawer": { template: "<div><slot /></div>" } },
    },
  })
  wrappers.push(wrapper)
  return wrapper
}
function choose(wrapper, changes) {
  const picker = wrapper.findComponent(TraceFilters)
  picker.vm.$emit("update:modelValue", { ...picker.props("modelValue"), ...changes })
}
afterEach(() => {
  wrappers.splice(0).forEach((w) => w.unmount())
  vi.unstubAllGlobals()
})

beforeEach(async () => {
  setActivePinia(createPinia())
  state.route = reactive({ query: {} })
  Socket.instances = []
  vi.stubGlobal("WebSocket", Socket)
  vi.clearAllMocks()
  sessionAPI.getHistoryIndex.mockReset().mockResolvedValue({ meta: {}, targets: ["alice"] })
  sessionAPI.getTree.mockReset().mockResolvedValue(null)
  sessionAPI.getSummary.mockReset().mockResolvedValue({ agents: ["alice"] })
  sessionAPI.getTurns.mockReset().mockImplementation(async (name, { agent, offset }) => ({
    agent,
    turns: [{ turn_index: 1001 }],
    total: 1001,
    offset,
  }))
  sessionAPI.getTimeline.mockReset().mockImplementation(async (name, { agent }) => ({
    agent,
    spans: [{ eid: 42, turn: 5, type: "tool_result", ts: 1 }],
    truncated: false,
  }))
  state.detail = useSessionDetailStore()
  state.rollup = useTurnRollupStore()
  state.timeline = useTraceTimelineStore()
  await state.detail.load("session-a")
  vi.spyOn(state.rollup, "load")
  vi.spyOn(state.rollup, "ensureTurn")
  state.router.replace.mockReset()
})

describe("TraceTab single-attempt discovery", () => {
  it.each([
    [200, 200],
    [404, 200],
    [200, 404],
    [404, 404],
    [500, 500],
    [500, 404],
    [404, 500],
  ])(
    "settles empty/error discovery (%s/%s) without an anonymous pair and permits retry",
    async (summaryCode, indexCode) => {
      const response = (code, data) =>
        code === 200
          ? Promise.resolve(data)
          : Promise.reject({ response: { status: code }, message: `HTTP ${code}` })
      sessionAPI.getSummary.mockImplementationOnce(() =>
        response(summaryCode, { agents: ["ch:team"] }),
      )
      sessionAPI.getHistoryIndex.mockImplementationOnce(() =>
        response(indexCode, { meta: {}, targets: [] }),
      )
      await state.detail.load("empty")
      const wrapper = mountTrace()
      await flushPromises()
      expect(sessionAPI.getTurns).not.toHaveBeenCalled()
      expect(sessionAPI.getTimeline).not.toHaveBeenCalled()
      expect(wrapper.text()).not.toContain("sessionViewer.trace.loading")
      if (summaryCode === 500 || indexCode === 500) {
        expect(wrapper.get('[role="alert"]').text()).toContain("HTTP 500")
        await wrapper.get('[role="alert"] button').trigger("click")
      } else {
        expect(wrapper.text()).toContain("sessionViewer.trace.empty")
        state.detail.requestReload()
      }
      await flushPromises()
      expect(sessionAPI.getTimeline.mock.calls.map(([, args]) => args.agent)).toEqual(["alice"])
      expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    },
  )

  it.each(["summary", "index"])(
    "loads once when only %s fails, retaining the discovery failure",
    async (failure) => {
      if (failure === "summary")
        sessionAPI.getSummary.mockRejectedValueOnce(new Error("unavailable"))
      else sessionAPI.getHistoryIndex.mockRejectedValueOnce(new Error("unavailable"))
      await state.detail.load("fallback")
      const wrapper = mountTrace()
      await flushPromises()
      expect(sessionAPI.getTimeline.mock.calls.map(([, args]) => args.agent)).toEqual(["alice"])
      expect(state.detail.summaryError || state.detail.error).toContain("unavailable")
      sessionAPI.getSummary.mockResolvedValueOnce({ agents: ["bob"] })
      await state.detail.loadSummary()
      await flushPromises()
      expect(wrapper.findComponent(TraceFilters).props("modelValue").agent).toBe("alice")
      expect(sessionAPI.getTimeline).toHaveBeenCalledTimes(1)
    },
  )

  it("keeps explicit choice over late metadata, dedupes repeated emits, and retries a timeline-only failure once", async () => {
    const summary = deferred()
    sessionAPI.getSummary.mockReturnValueOnce(summary.promise)
    sessionAPI.getTimeline.mockRejectedValueOnce(new Error("timeline offline"))
    sessionAPI.getTurns.mockImplementation(async (name, { agent }) => ({
      agent,
      turns: [{ turn_index: 1 }],
      total: 1,
    }))
    const loading = state.detail.load("explicit")
    const wrapper = mountTrace()
    choose(wrapper, { agent: "alice" })
    await flushPromises()
    choose(wrapper, { agent: "alice" })
    await flushPromises()
    summary.resolve({ agents: ["bob", "alice"] })
    await loading
    await flushPromises()
    expect(sessionAPI.getTurns).toHaveBeenCalledTimes(1)
    expect(sessionAPI.getTimeline).toHaveBeenCalledTimes(1)
    expect(wrapper.findComponent(TraceTurnGroup).exists()).toBe(true)
    expect(wrapper.get('[role="alert"]').text()).toContain("timeline offline")
    await wrapper.get('[role="alert"] button').trigger("click")
    await flushPromises()
    expect(sessionAPI.getTimeline.mock.calls.map(([, args]) => args.agent)).toEqual([
      "alice",
      "alice",
    ])
    expect(sessionAPI.getTurns).toHaveBeenCalledTimes(2)
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    choose(wrapper, { agent: "bob" })
    await flushPromises()
    choose(wrapper, { agent: "alice" })
    await flushPromises()
    expect(sessionAPI.getTimeline.mock.calls.map(([, args]) => args.agent)).toEqual([
      "alice",
      "alice",
      "bob",
      "alice",
    ])
  })

  it("says how many seconds a turn took", () => {
    const turn = { turn_index: 1, started_at: 1798121284.4, ended_at: 1798121345.2 }
    const row = mount(TraceTurnGroup, { props: { turn, sessionName: "s" } })
    expect(row.text()).toContain("61 s")
  })

  it("attaches only to a ready agent and ignores stale socket events after agent changes", async () => {
    const summary = deferred()
    sessionAPI.getSummary.mockReturnValueOnce(summary.promise)
    const loading = state.detail.load("live")
    const wrapper = mountTrace()
    choose(wrapper, { live: true })
    await flushPromises()
    expect(Socket.instances).toHaveLength(0)
    summary.resolve({ agents: ["bob", "alice"] })
    await loading
    await flushPromises()
    expect(Socket.instances.map((s) => s.url)).toEqual([
      "ws://localhost/ws/sessions/live/events?agent=bob",
    ])
    const old = Socket.instances[0]
    old.event({ event_id: 100, type: "text", ts: 1, turn_index: 1 })
    await flushPromises()
    expect(state.timeline.records.map((r) => r.eid)).toContain(100)
    choose(wrapper, { agent: "alice" })
    await flushPromises()
    old.event({ event_id: 101, type: "text", ts: 1, turn_index: 1 })
    Socket.instances[1].event({ event_id: 102, type: "text", ts: 1, turn_index: 1 })
    await flushPromises()
    expect(state.timeline.records.map((r) => r.eid)).toEqual([42, 102])
    state.detail.requestReload()
    await flushPromises()
    expect(Socket.instances).toHaveLength(2)
    expect(sessionAPI.getTimeline.mock.calls.map(([, args]) => args.agent)).toEqual([
      "bob",
      "alice",
      "alice",
    ])
  })

  it("invalidates stale A-B-A attempts and opens deep links only on the current rows, independent of other scopes", async () => {
    const firstTurns = deferred(),
      firstTimeline = deferred()
    sessionAPI.getTurns.mockReturnValueOnce(firstTurns.promise)
    sessionAPI.getTimeline.mockReturnValueOnce(firstTimeline.promise)
    const wrapper = mountTrace()
    await flushPromises()
    state.route.query.turn = "5"
    await state.detail.load("B")
    await flushPromises()
    const currentTurns = deferred(),
      currentTimeline = deferred()
    sessionAPI.getTurns.mockReturnValueOnce(currentTurns.promise)
    sessionAPI.getTimeline.mockReturnValueOnce(currentTimeline.promise)
    await state.detail.load("session-a")
    await flushPromises()
    state.rollup.ensureTurn.mockClear()
    firstTurns.resolve({ agent: "alice", turns: [{ turn_index: 5 }], total: 1 })
    firstTimeline.reject(new Error("old timeline"))
    await flushPromises()
    expect(state.rollup.turns).toEqual([])
    expect(state.rollup.loading).toBe(true)
    expect(state.timeline.loading).toBe(true)
    expect(state.timeline.error).toBe("")
    expect(state.rollup.ensureTurn).not.toHaveBeenCalled()
    const otherDetail = useSessionDetailStore("other")
    await otherDetail.load("other-session")
    mountTrace("other")
    await flushPromises()
    expect(state.rollup.loading).toBe(true)
    currentTurns.resolve({ agent: "alice", turns: [{ turn_index: 5 }], total: 1 })
    currentTimeline.resolve({ agent: "alice", spans: [] })
    await flushPromises()
    expect(state.rollup.ensureTurn).toHaveBeenCalledTimes(1)
    expect(wrapper.findComponent(TraceTurnGroup).props("expanded")).toBe(true)
    expect(useTurnRollupStore("other").sessionName).toBe("other-session")
  })

  it("allows a fresh activation without clearing Cost's newer aggregate generation", async () => {
    const trace = mountTrace()
    await flushPromises()
    const aggregate = deferred()
    sessionAPI.getTurns.mockReturnValueOnce(aggregate.promise)
    const cost = shallowMount(CostTab)
    wrappers.push(cost)
    trace.unmount()
    expect(state.rollup.loading).toBe(true)
    expect(state.rollup.aggregate).toBe(true)
    aggregate.resolve({ turns: [{ turn_index: 8, tokens_in: 20 }], total: 1 })
    await flushPromises()
    expect(state.rollup.turns[0].turn_index).toBe(8)
    cost.unmount()
    const fresh = mountTrace()
    await flushPromises()
    expect(state.rollup.aggregate).toBe(false)
    expect(state.rollup.turns[0].turn_index).toBe(1001)
    expect(sessionAPI.getTimeline).toHaveBeenCalledTimes(2)
    expect(fresh.findComponent(TraceFilters).props("modelValue").agent).toBe("alice")
  })

  it.each(["index", "summary"])(
    "waits for the unfiltered summary with %s first, then keeps one pair through metadata and filter changes",
    async (first) => {
      const index = deferred(),
        summary = deferred(),
        tree = deferred()
      sessionAPI.getHistoryIndex.mockReturnValueOnce(index.promise)
      sessionAPI.getSummary.mockReturnValueOnce(summary.promise)
      sessionAPI.getTree.mockReturnValueOnce(tree.promise)
      sessionAPI.getTurns.mockImplementation(async (name, { agent }) => ({
        agent,
        turns: [{ turn_index: 1 }],
        total: 1,
      }))
      const loading = state.detail.load("discovery")
      const wrapper = mountTrace()
      await flushPromises()
      expect(sessionAPI.getTurns).not.toHaveBeenCalled()
      expect(sessionAPI.getTimeline).not.toHaveBeenCalled()
      if (first === "index") {
        index.resolve({ meta: { viewer_default_agent: "alice" }, targets: ["alice"] })
        await flushPromises()
        expect(sessionAPI.getTurns).not.toHaveBeenCalled()
      }
      summary.resolve({
        agents: ["bob", "attached:worker", "alice"],
        totals: { tokens: { prompt: 20 } },
      })
      await flushPromises()
      expect(sessionAPI.getTurns.mock.calls.map(([, args]) => args.agent)).toEqual(["bob"])
      expect(sessionAPI.getTimeline.mock.calls.map(([, args]) => args.agent)).toEqual(["bob"])
      index.resolve({ meta: {}, targets: ["alice"] })
      tree.resolve({ name: "late" })
      await loading
      await flushPromises()
      choose(wrapper, { agent: "bob" })
      await flushPromises()
      choose(wrapper, { agent: "bob", search: "query", errorsOnly: true, typeChips: ["tool"] })
      await flushPromises()
      expect(sessionAPI.getTurns).toHaveBeenCalledTimes(1)
      expect(sessionAPI.getTimeline).toHaveBeenCalledTimes(1)
      expect(state.detail.summary.totals.tokens.prompt).toBe(20)
      choose(wrapper, { agent: "" })
      await flushPromises()
      expect(wrapper.findComponent(TraceFilters).props("modelValue").agent).toBe("bob")
      expect(sessionAPI.getTurns).toHaveBeenCalledTimes(1)
      sessionAPI.getSummary.mockResolvedValueOnce({
        agents: ["alice", "bob"],
        totals: { tokens: { prompt: 40 } },
      })
      state.detail.requestReload()
      await flushPromises()
      expect(sessionAPI.getTurns.mock.calls.map(([, args]) => args.agent)).toEqual(["bob", "bob"])
      expect(sessionAPI.getTimeline).toHaveBeenCalledTimes(2)
      expect(state.detail.summary.totals.tokens.prompt).toBe(40)
    },
  )

  it("honors explicit choice while discovery is pending and clearing resumes discovery rather than retaining that choice", async () => {
    const summary = deferred()
    sessionAPI.getSummary.mockReturnValueOnce(summary.promise)
    sessionAPI.getTurns.mockResolvedValue({ agent: "alice", turns: [], total: 0 })
    const loading = state.detail.load("explicit")
    const wrapper = mountTrace()
    choose(wrapper, { agent: "alice" })
    await flushPromises()
    expect(sessionAPI.getTimeline.mock.calls.map(([, args]) => args.agent)).toEqual(["alice"])
    choose(wrapper, { agent: "" })
    await flushPromises()
    expect(sessionAPI.getTimeline).toHaveBeenCalledTimes(1)
    summary.resolve({ agents: ["bob", "alice"] })
    await loading
    await flushPromises()
    expect(sessionAPI.getTimeline.mock.calls.map(([, args]) => args.agent)).toEqual([
      "alice",
      "bob",
    ])
  })
})

describe("TraceTab long-session navigation", () => {
  it.each([1000, 1001])(
    "preserves the %s-turn latest-window and older-page HTTP contract",
    async (total) => {
      sessionAPI.getTurns.mockImplementation(async (name, { agent, offset, limit }) => ({
        agent,
        turns: [{ turn_index: offset === 0 && limit === 1 ? 1 : total }],
        total,
        offset,
      }))
      const wrapper = mountTrace()
      await flushPromises()
      expect(sessionAPI.getTurns.mock.calls.map(([, args]) => args.offset)).toEqual(
        total === 1000 ? [0] : [0, 1],
      )
      expect(sessionAPI.getTimeline).toHaveBeenCalledTimes(1)
      expect(state.rollup.turns[0].turn_index).toBe(total)
      if (total > 1000) {
        const older = wrapper
          .findAll("button")
          .find((b) => b.text() === "sessionViewer.trace.turn.loadEarlier")
        await older.trigger("click")
        await flushPromises()
        expect(sessionAPI.getTurns).toHaveBeenLastCalledWith("session-a", {
          agent: "alice",
          aggregate: false,
          offset: 0,
          limit: 1,
        })
        expect(state.rollup.turns.map((t) => t.turn_index)).toEqual([1, 1001])
      }
    },
  )
  it("reconsiders excluded search turns on refresh and searches the newly selected agent", async () => {
    sessionAPI.getTurns.mockImplementation(async (name, { agent }) => ({
      agent,
      turns: [{ turn_index: 5 }],
      total: 1,
    }))
    const wrapper = mountTrace()
    await flushPromises()
    choose(wrapper, { search: "needle" })
    await flushPromises()
    expect(wrapper.findComponent(TraceTurnGroup).props("expanded")).toBe(true)
    wrapper.findComponent(TraceTurnGroup).vm.$emit("matches", 5, 0)
    await flushPromises()
    expect(wrapper.findComponent(TraceTurnGroup).exists()).toBe(false)
    state.detail.requestReload()
    await flushPromises()
    expect(wrapper.findComponent(TraceTurnGroup).exists()).toBe(true)
    expect(wrapper.findComponent(TraceTurnGroup).props("expanded")).toBe(true)
    choose(wrapper, { agent: "bob" })
    await flushPromises()
    expect(wrapper.findComponent(TraceTurnGroup).props("expanded")).toBe(true)
    expect(wrapper.findComponent(TraceTurnGroup).props("agent")).toBe("bob")
  })
  it("opens a sub-agent conversation without changing the trace agent", async () => {
    const wrapper = mountTrace()
    await flushPromises()

    const filtersBefore = state.rollup.agent
    const loadCallsBefore = state.rollup.load.mock.calls.length
    wrapper.findComponent(TraceEventDetail).vm.$emit("open-conversation", {
      jobId: "agent_explore_11111111",
      name: "explore",
      run: 2,
      parent: "alice",
    })
    await flushPromises()

    const panel = wrapper.findComponent(SubagentConversationPanel)
    expect(panel.exists()).toBe(true)
    expect(panel.props()).toMatchObject({
      sessionId: "session-a",
      parent: "alice",
      jobId: "agent_explore_11111111",
      name: "explore",
      run: 2,
      live: false,
    })
    expect(state.rollup.agent).toBe(filtersBefore)
    expect(state.rollup.load).toHaveBeenCalledTimes(loadCallsBefore)
  })

  it("uses the runtime graph scope for a store-backed conversation in a live Inspector", async () => {
    state.detail.live = true
    state.detail.meta = { session_id: "creature-123" }
    state.detail.name = "graph-456"
    const wrapper = mountTrace()
    await flushPromises()

    wrapper.findComponent(TraceEventDetail).vm.$emit("open-conversation", {
      jobId: "agent_explore_11111111",
      name: "explore",
      run: 2,
      parent: "alice",
    })
    await flushPromises()

    expect(wrapper.findComponent(SubagentConversationPanel).props()).toMatchObject({
      sessionId: "graph-456",
      parent: "alice",
      live: false,
      fill: true,
      showBack: true,
    })

    wrapper.findComponent(SubagentConversationPanel).vm.$emit("back")
    await flushPromises()

    expect(wrapper.findComponent(SubagentConversationPanel).exists()).toBe(false)
    expect(wrapper.findComponent(TraceEventDetail).exists()).toBe(true)
  })

  it("feeds terminal completion ids from turn rollup breakdowns to the detail pane", async () => {
    const turns = [
      {
        turn_index: 1001,
        subagent_breakdown: [
          { job_id: "agent_explore_11111111", has_error: false },
          { job_id: "", has_error: false },
        ],
      },
      { turn_index: 1002 },
    ]
    sessionAPI.getTurns.mockResolvedValue({ agent: "alice", turns, total: 2 })
    const wrapper = mountTrace()
    await flushPromises()

    expect(wrapper.findComponent(TraceEventDetail).props("completedJobIds")).toEqual([
      "agent_explore_11111111",
    ])
  })

  it("resolves a missing turn before routing to a selected timeline span", async () => {
    const wrapper = mountTrace()
    await flushPromises()
    sessionAPI.getTurns.mockResolvedValueOnce({
      agent: "alice",
      turns: [{ turn_index: 5 }],
      total: 1,
    })

    wrapper.findComponent(TraceTimeline).vm.$emit("select-span", {
      turn: 5,
      index: 42,
      member: null,
    })
    await flushPromises()

    expect(state.rollup.ensureTurn).toHaveBeenCalledWith(5)
    const row = wrapper
      .findAllComponents(TraceTurnGroup)
      .find((one) => one.props("turn").turn_index === 5)
    expect(row.props("expanded")).toBe(true)
  })

  it("says that there are no turns only when that was read, and keeps those it has", async () => {
    state.detail.live = true
    sessionAPI.getTurns.mockRejectedValueOnce(new Error("away"))
    const wrapper = mountTrace()
    const empty = () => wrapper.find("[data-test=trace-empty]").exists()
    const rows = () => wrapper.findAllComponents(TraceTurnGroup).length
    await flushPromises()
    expect([empty(), rows(), state.detail.misses]).toEqual([false, 0, 1])
    expect(await readOn(state.detail)).toBe(true)
    await flushPromises()
    expect(rows()).toBe(1)
    sessionAPI.getTurns.mockRejectedValueOnce(new Error("away"))
    expect(await readOn(state.detail)).toBe(false)
    await flushPromises()
    expect([empty(), rows()]).toEqual([false, 1])
    sessionAPI.getTurns.mockResolvedValue({ agent: "alice", turns: [], total: 0, offset: 0 })
    choose(wrapper, { agent: "bob" })
    await flushPromises()
    expect(empty()).toBe(true)
  })

  it("looks for what a filter wants in the whole turn, and reads on after a failure", async () => {
    const pages = Array.from({ length: 12 }, (_, n) => ({
      events: [{ event_id: n + 1, turn_index: 1, type: n === 11 ? "compact_start" : "text" }],
      next_cursor: n === 11 ? null : n + 1,
    }))
    let fails = false
    sessionAPI.getEvents.mockImplementation(async (name, { cursor }) => {
      if (fails) throw new Error("away")
      return pages[cursor ?? 0]
    })
    state.detail.live = true
    const turn = mount(TraceTurnGroup, {
      props: { turn: { turn_index: 1 }, agent: "alice", sessionName: "session-a", expanded: true },
    })
    wrappers.push(turn)
    const has = (what) => turn.find(what).exists()
    await flushPromises()
    fails = true
    await turn.setProps({ filters: { typeChips: ["compact"] } })
    await flushPromises()
    expect([has("[data-test=turn-failed]"), has("[data-test=turn-empty]")]).toEqual([true, false])
    fails = false
    expect(await readOn(state.detail)).toBe(true)
    await flushPromises()
    expect([has("[data-event-id='12']"), has("[data-test=turn-failed]")]).toEqual([true, false])
    await turn.setProps({ filters: { typeChips: ["reasoning"] } })
    await flushPromises()
    expect(has("[data-test=turn-empty]")).toBe(true)
  })

  it("adds what a running session does and leaves what the reader opened and chose", async () => {
    let turns = [{ turn_index: 1 }, { turn_index: 2, tool_calls: 1 }]
    let spans = [
      { eid: 10, turn: 1, type: "text", ts: 1 },
      { eid: 20, turn: 2, type: "tool_call", ts: 2 },
    ]
    sessionAPI.getTurns.mockImplementation(async (name, { agent }) => {
      return { agent, turns, total: turns.length, offset: 0 }
    })
    sessionAPI.getTimeline.mockImplementation(async (name, { agent }) => {
      return { agent, spans, total: spans.length, limit: 20000 }
    })
    const wrapper = mountTrace()
    choose(wrapper, { agent: "bob" })
    await flushPromises()
    const rows = () => wrapper.findAllComponents(TraceTurnGroup).map((one) => one.props())
    wrapper.findAllComponents(TraceTurnGroup)[0].vm.$emit("toggle", 1)
    const lanes = () => wrapper.findComponent(TraceTimeline)
    const chosen = { start: 0, end: 2 }
    lanes().vm.$emit("update:range", chosen)
    await flushPromises()
    const [first] = rows()

    turns = [...turns.slice(0, 1), { turn_index: 2, tool_calls: 2 }, { turn_index: 3 }]
    spans = [...spans, { eid: 30, turn: 2, type: "tool_result", ts: 3 }]
    await readOn(state.detail)
    await flushPromises()
    expect(lanes().props("range")).toEqual(chosen)
    lanes().vm.$emit("update:range", null)
    await flushPromises()
    expect(rows().map((row) => [row.turn.turn_index, row.expanded, row.lastEventId])).toEqual([
      [1, true, 10],
      [2, false, 30],
      [3, false, 0],
    ])
    // A row that says the same is not drawn again.
    expect(rows()[0].turn).toBe(first.turn)

    // Another tab was in front meanwhile.
    wrapper.unmount()
    mountTrace()
    await flushPromises()
    const again = wrappers
      .at(-1)
      .findAllComponents(TraceTurnGroup)
      .map((one) => one.props())
    expect(again.map((row) => [row.agent, row.expanded])).toEqual([
      ["bob", true],
      ["bob", false],
      ["bob", false],
    ])
  })
})
