import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { inject, provide } from "vue"

const api = vi.hoisted(() => ({
  list: vi.fn(),
  preflightResume: vi.fn(),
  resume: vi.fn(),
  delete: vi.fn(),
  deleteSeveral: vi.fn(),
  getExchanges: vi.fn(),
  setTitle: vi.fn(),
  getMarks: vi.fn(),
  setMarks: vi.fn(),
  setSummaryText: vi.fn(),
  refreshSummary: vi.fn(),
  indexReading: vi.fn(),
  choices: vi.fn(async () => ({ oldest: "", creatures: [] })),
}))
const instances = vi.hoisted(() => ({ fetchOne: vi.fn(), fetchAll: vi.fn() }))
const cluster = vi.hoisted(() => ({
  showPickers: false,
  sites: [],
  isCluster: false,
  awayKey: "",
  away: null,
  awayOf: (id) => (cluster.away?.sessions.includes(id) ? cluster.away : null),
}))
const messages = vi.hoisted(() => ({
  success: vi.fn(),
  error: vi.fn(),
  confirm: vi.fn(),
  prompt: vi.fn(),
}))

const projectsApi = vi.hoisted(() => ({ list: vi.fn() }))
vi.mock("@/platform/api/api", () => ({
  attachAPI: { getCreaturePolicies: vi.fn() },
  sessionAPI: api,
  projectsAPI: projectsApi,
}))
vi.mock("@/state/sessions/instances", () => ({ useInstancesStore: () => instances }))
vi.mock("@/state/machines/cluster", () => ({
  readsRunning: () => {},
  useClusterStore: () => cluster,
}))
vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({
    t: (key, { done, total } = {}) => (total ? `${key} ${done}/${total}` : key),
    locale: { value: "en" },
  }),
}))
vi.mock("element-plus", () => ({
  ElMessage: { success: messages.success, error: messages.error },
  ElMessageBox: { confirm: messages.confirm, prompt: messages.prompt },
}))
vi.mock("@/features/history/search/BuildEmbeddingsModal.vue", () => ({
  default: {
    name: "BuildEmbeddingsModal",
    props: ["modelValue", "sessionName", "rebuild"],
    template: "<div data-test='build' :data-session='sessionName' :data-rebuild='rebuild' />",
  },
}))

import "@/design/dialog/elementQuestions"
import HistoryPage from "./HistoryPage.vue"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useTabsStore } from "@/state/tabs/tabs"
import { installWorkspaceResumeResolver } from "@/state/resume/workdirPrompt"

const stubs = {
  ElDropdown: {
    emits: ["command"],
    setup(_, { emit }) {
      provide("pick", (cmd) => emit("command", cmd))
    },
    template: "<div><slot /><slot name='dropdown' /></div>",
  },
  ElDropdownMenu: { template: "<div><slot /></div>" },
  ElDropdownItem: {
    props: ["command", "disabled"],
    setup() {
      return { pick: inject("pick") }
    },
    template:
      "<button type='button' :data-cmd='command' :disabled='disabled' @click='pick(command)'><slot /></button>",
  },
  ElSelect: {
    props: ["modelValue"],
    emits: ["update:modelValue"],
    template:
      "<select :value='modelValue' @change=\"$emit('update:modelValue', $event.target.value)\"><slot /></select>",
  },
  ElOption: { props: ["value", "label"], template: "<option :value='value'>{{ label }}</option>" },
}

const row = (w, key) => w.find(`[data-test="history-row-${key}"]`)
const mountPage = (props = {}) => mount(HistoryPage, { props, global: { stubs } })

let uninstall
beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  cluster.showPickers = false
  cluster.away = null
  cluster.sites = []
  api.list.mockResolvedValue({
    sessions: [
      {
        name: "saved",
        terrarium_name: "Saved team",
        config_type: "terrarium",
        on_node: "worker-1",
      },
    ],
    total: 1,
  })
  api.delete.mockResolvedValue({ joined: [] })
  api.preflightResume.mockResolvedValue({ ready: true, gaps: [] })
  api.resume.mockResolvedValue({
    instance_id: "graph_1",
    type: "terrarium",
    session_name: "Saved team",
  })
  instances.fetchOne.mockRejectedValue(new Error("detail unavailable"))
  projectsApi.list.mockResolvedValue({
    projects: [
      { id: "p-app", name: "app", path: "/work/app", session_count: 2 },
      { id: "p-lib", name: "lib", path: "/work/lib", session_count: 1 },
    ],
    unassigned: { session_count: 1, running_count: 0, last_active: null },
  })
})
afterEach(() => {
  uninstall?.()
  uninstall = undefined
  vi.useRealTimers()
})

const liveRow = (over = {}) => ({
  id: "conv",
  saved_name: "saved",
  runtime_id: "graph_live",
  is_live: true,
  config_name: "Saved team",
  type: "terrarium",
  ...over,
})

describe("HistoryPage: a server that reads its session files first", () => {
  afterEach(() => vi.useRealTimers())

  it("counts them until the list is there, then asks no more", async () => {
    vi.useFakeTimers()
    let answer
    api.list.mockImplementation(() => new Promise((done) => (answer = done)))
    const reading = (done) => ({ done, total: 2000, after_update: true })
    api.indexReading.mockResolvedValueOnce(reading(640)).mockRejectedValueOnce(new Error("busy"))
    api.indexReading.mockResolvedValue(reading(1280))
    const w = mountPage()
    const said = () => w.find('[data-test="history-loading"]').text()
    await flushPromises()
    expect(said()).toBe("sessions.loading")
    await vi.advanceTimersByTimeAsync(500)
    expect(said()).toBe("history.readingAfterUpdate 640/2,000")
    await vi.advanceTimersByTimeAsync(500)
    expect(said()).toBe("history.readingAfterUpdate 640/2,000")
    await vi.advanceTimersByTimeAsync(500)
    expect(said()).toBe("history.readingAfterUpdate 1,280/2,000")
    answer({ sessions: [{ name: "saved" }], total: 1 })
    await flushPromises()
    expect(row(w, "saved").exists()).toBe(true)
    const asked = api.indexReading.mock.calls.length
    await vi.advanceTimersByTimeAsync(5000)
    expect(api.indexReading.mock.calls.length).toBe(asked)
  })
})

describe("HistoryPage: a search for what was said", () => {
  it("goes on while the server reads, says what it could not read, and opens at the place", async () => {
    vi.useFakeTimers()
    const found = { name: "saved", title: "Proxy", said: { text: "the lantern cookie", turn: 2 } }
    const w = mountPage()
    await flushPromises()
    const answers = [
      { sessions: [], total: 0, unread: 5 },
      { sessions: [found], total: 1, unread: 2 },
      { sessions: [found], total: 1, unread: 2 },
    ]
    api.list.mockClear()
    api.list.mockImplementation(async () => answers.shift())
    await w.find('[data-test="history-search"]').setValue("lantern")
    await vi.advanceTimersByTimeAsync(400)
    await flushPromises()
    const asked = api.list.mock.calls.map(([params]) => [params.search, Boolean(params.read)])
    expect(asked).toEqual([
      ["lantern", false],
      ["lantern", true],
      ["lantern", true],
    ])
    expect(w.find('[data-test="history-unread"]').text()).toContain("history.notSearched")
    expect(w.find('[data-test="history-said"] mark').text()).toBe("lantern")
    await row(w, "saved").find('[data-test="history-view"]').trigger("click")
    expect(useTabsStore().byId["session:saved"].search).toBe("lantern")
  })
})

describe("HistoryPage: sessions kept on top or put away", () => {
  const listed = (...names) => names.map((name) => ({ name, title: name }))

  it("puts several away at once, shows them again on request, and a search says so", async () => {
    api.list.mockResolvedValue({ sessions: listed("one", "two", "three"), total: 3, hidden: 0 })
    const w = mountPage()
    await flushPromises()
    expect(api.list).toHaveBeenLastCalledWith(
      expect.objectContaining({ pinnedFirst: true, hidden: false }),
    )
    expect(w.find('[data-test="history-show-hidden"]').exists()).toBe(false)
    await w.find('[data-test="history-choose"]').trigger("click")
    for (const name of ["one", "three"])
      await row(w, name).find('[data-test="history-pick"]').trigger("click")
    api.setMarks.mockResolvedValue({ pinned: [], hidden: ["one", "three"] })
    api.list.mockResolvedValue({ sessions: listed("two"), total: 1, hidden: 2 })
    await w.find('[data-test="history-hide-chosen"]').trigger("click")
    await flushPromises()
    expect(api.setMarks).toHaveBeenCalledWith(["one", "three"], { hidden: true })
    expect(row(w, "one").exists()).toBe(false)

    api.list.mockResolvedValue({ sessions: listed("one", "two", "three"), total: 3, hidden: 0 })
    expect(w.find('[data-test="history-show-hidden"]').text()).toBe("2")
    await w.find('[data-test="history-show-hidden"]').trigger("click")
    await flushPromises()
    expect(api.list.mock.lastCall[0]).toMatchObject({ hidden: true })
    const says = (name) => row(w, name).find('[data-test="history-hidden"]').exists()
    expect([says("one"), says("two")]).toEqual([true, false])

    vi.useFakeTimers()
    await w.find('[data-test="history-search"]').setValue("one")
    api.list.mockResolvedValue({ sessions: listed("one"), total: 1 })
    await vi.advanceTimersByTimeAsync(400)
    expect(api.list.mock.lastCall[0]).not.toHaveProperty("hidden")
    expect(says("one")).toBe(true)
  })

  it("asks for the conversations of Studio with the eye, beside a search as well", async () => {
    const raised = { creature: "tea", folder: "/w/creatures/tea", part: "compared", now: false }
    const rows = [{ name: "own" }, { name: "try", studio: raised }]
    api.list.mockImplementation(async ({ studio }) =>
      studio
        ? { sessions: rows, total: 2, hidden: 0 }
        : { sessions: [rows[0]], total: 1, hidden: 1 },
    )
    const w = mountPage()
    await flushPromises()
    vi.useFakeTimers()
    await w.find('[data-test="history-search"]').setValue("tulips")
    await vi.advanceTimersByTimeAsync(400)
    expect(row(w, "try").exists()).toBe(false)
    await w.find('[data-test="history-show-hidden"]').trigger("click")
    await vi.advanceTimersByTimeAsync(400)
    expect(row(w, "try").find('[data-test="history-studio"]').text()).toBe("Studio · tea")
  })

  it("does not wait for the server to look through its files", async () => {
    const looks = []
    const answer = { sessions: listed("one", "two"), total: 2 }
    api.list.mockImplementation(({ refresh }) =>
      refresh ? new Promise((resolve) => looks.push(resolve)) : Promise.resolve(answer),
    )
    const w = mountPage()
    await flushPromises()
    await w.find('[data-test="history-refresh"]').trigger("click")
    api.setMarks.mockResolvedValue({ pinned: [], hidden: ["one"] })
    Object.assign(answer, { sessions: listed("two"), total: 1, hidden: 1 })
    await row(w, "one").find('[data-cmd="hide"]').trigger("click")
    await flushPromises()
    expect(row(w, "one").exists()).toBe(false)
    looks.at(-1)({ sessions: listed("two", "found"), total: 2, hidden: 1 })
    await flushPromises()
    expect(row(w, "found").exists()).toBe(true)
  })

  it("marks a team under the names of all its parts, from the menu of its row", async () => {
    const parts = [{ name: "saved" }, { name: "other" }]
    api.list.mockResolvedValue({ sessions: [{ name: "saved", parts }], total: 1 })
    const w = mountPage()
    await flushPromises()
    api.setMarks.mockResolvedValue({ pinned: ["saved", "other"], hidden: [] })
    await row(w, "saved").find('[data-cmd="pin"]').trigger("click")
    await flushPromises()
    expect(api.setMarks).toHaveBeenCalledWith(["saved", "other"], { pinned: true })
    expect(row(w, "saved").find('[data-test="history-pinned"]').exists()).toBe(true)
    expect(row(w, "saved").find('[data-cmd="unpin"]').exists()).toBe(true)
  })
})

describe("HistoryPage: a session that runs", () => {
  it("offers Open, which goes to the running one and resumes nothing", async () => {
    useConversationsStore().rows = [liveRow()]
    const openSurface = vi.spyOn(useTabsStore(), "openSurface").mockResolvedValue()
    const w = mountPage()
    await flushPromises()
    const button = row(w, "saved").find('[data-test="history-resume"]')
    expect(button.text()).toBe("common.open")
    await button.trigger("click")
    await flushPromises()
    expect(openSurface).toHaveBeenCalledWith("graph_live", "chat", expect.anything())
    expect(api.preflightResume).not.toHaveBeenCalled()
    expect(api.resume).not.toHaveBeenCalled()
    expect(button.element.disabled).toBe(false)
  })

  it("offers Resume again once it stops", async () => {
    const conversations = useConversationsStore()
    conversations.rows = [liveRow()]
    const w = mountPage()
    await flushPromises()
    conversations.rows = [liveRow({ is_live: false, runtime_id: null })]
    await w.vm.$nextTick()
    expect(row(w, "saved").find('[data-test="history-resume"]').text()).toBe("common.resume")
  })

  it("no longer says that it runs once it ended", async () => {
    const conversations = useConversationsStore()
    const saved = (more) => ({ sessions: [{ name: "saved", ...more }], total: 1 })
    api.list.mockResolvedValue(saved({ lifecycle: { live: true } }))
    conversations.rows = [liveRow()]
    const w = mountPage()
    await flushPromises()
    const running = () => row(w, "saved").find('[data-test="history-status-running"]').exists()
    expect(running()).toBe(true)
    api.list.mockResolvedValue(saved({ stop_reason: "user", lifecycle: { live: false } }))
    conversations.rows = []
    await flushPromises()
    expect(running()).toBe(false)
  })
})

describe("HistoryPage: a running team", () => {
  it("names its machines, and the one that is away", async () => {
    useConversationsStore().rows = [liveRow()]
    const parts = [
      { name: "saved", node_id: "bay", lifecycle: { live: true } },
      { name: "other", node_id: "box", stop_reason: "away" },
    ]
    api.list.mockResolvedValue({
      sessions: [{ name: "saved", lifecycle: { live: true }, parts }],
      total: 1,
    })
    const w = mountPage()
    await flushPromises()
    expect(row(w, "saved").find('[data-test="history-machine"]').exists()).toBe(true)
    expect(row(w, "saved").find('[data-test="history-part-away"]').attributes("title")).toBe("box")
  })
})

describe("HistoryPage: a session the open list does not know yet", () => {
  it("reads the open list again, so that Open replaces Resume", async () => {
    const conversations = useConversationsStore()
    const fetchAll = vi.spyOn(conversations, "fetchAll").mockImplementation(async () => {
      conversations.rows = [liveRow()]
    })
    const w = mountPage()
    await flushPromises()
    expect(fetchAll).not.toHaveBeenCalled()

    api.list.mockResolvedValue({
      sessions: [{ name: "saved", lifecycle: { live: true } }],
      total: 1,
    })
    await w.find("[data-test='history-refresh']").trigger("click")
    await flushPromises()
    expect(row(w, "saved").find('[data-test="history-resume"]').text()).toBe("common.open")
    await w.find("[data-test='history-refresh']").trigger("click")
    await flushPromises()
    expect(fetchAll).toHaveBeenCalledTimes(1)
  })
})

describe("HistoryPage: a server that brings its sessions back", () => {
  it("says so until each one runs, or did not come back, then asks no more", async () => {
    vi.useFakeTimers()
    const listed = (...reasons) => ({
      sessions: ["saved", "other"].map((name, i) => ({ name, stop_reason: reasons[i] })),
      total: 2,
    })
    api.list.mockResolvedValue(listed("coming", "coming"))
    const w = mountPage()
    await flushPromises()
    const says = (name, status) => row(w, name).find(`[data-test="history-status-${status}"]`)
    expect(says("saved", "coming").exists() && says("other", "coming").exists()).toBe(true)

    await vi.advanceTimersByTimeAsync(10000)
    expect(api.list).toHaveBeenCalledTimes(1)
    useConversationsStore().rows = [liveRow()]
    await flushPromises()
    expect(says("saved", "running").exists() && says("other", "coming").exists()).toBe(true)
    expect(api.list).toHaveBeenCalledTimes(2)

    api.list.mockResolvedValue(listed(null, "crash"))
    await vi.advanceTimersByTimeAsync(15000)
    expect(says("other", "crashed").exists()).toBe(true)
    expect(api.list).toHaveBeenCalledTimes(3)
    await vi.advanceTimersByTimeAsync(60000)
    expect(api.list).toHaveBeenCalledTimes(3)
  })
})

describe("HistoryPage: resume", () => {
  it("resumes where the session last ran and opens it named by the server", async () => {
    const tabs = useTabsStore()
    const openSurface = vi.spyOn(tabs, "openSurface").mockResolvedValue()
    const w = mountPage()
    await flushPromises()
    await row(w, "saved").find('[data-test="history-resume"]').trigger("click")
    await flushPromises()
    expect(api.preflightResume).toHaveBeenCalledWith("saved", { onNode: "worker-1" })
    expect(api.resume).toHaveBeenCalledWith(
      "saved",
      expect.objectContaining({ onNode: "worker-1" }),
    )
    expect(openSurface).toHaveBeenCalledWith("graph_1", "chat", {
      config_name: "Saved team",
      type: "terrarium",
    })
    expect(instances.fetchAll).toHaveBeenCalled()
    expect(messages.success).toHaveBeenCalled()
  })

  it("resumes on the picked machine, with the inspector from the row menu", async () => {
    cluster.showPickers = true
    cluster.sites = [
      { nodeId: "_host", isHost: true },
      { nodeId: "worker-2", isHost: false },
    ]
    const tabs = useTabsStore()
    const openSurface = vi.spyOn(tabs, "openSurface").mockResolvedValue()
    const w = mountPage()
    await flushPromises()
    await w.find('[data-test="history-resume-on"]').setValue("worker-2")
    await row(w, "saved").find('[data-cmd="resumeInspector"]').trigger("click")
    await flushPromises()
    expect(api.resume).toHaveBeenCalledWith(
      "saved",
      expect.objectContaining({ onNode: "worker-2" }),
    )
    expect(openSurface.mock.calls.map((c) => c[1])).toEqual(["chat", "inspector"])
  })

  it("says what taking a session over from an away machine means, once another one is picked", async () => {
    cluster.showPickers = true
    cluster.sites = [{ nodeId: "worker-2", isHost: false }]
    cluster.away = { nodeId: "worker-1", since: null, sessions: ["saved"] }
    const w = mountPage()
    await flushPromises()
    expect(row(w, "saved").find('[data-test="history-takeover"]').exists()).toBe(false)
    await w.find('[data-test="history-resume-on"]').setValue("worker-2")
    expect(row(w, "saved").find('[data-test="history-takeover"]').text()).toContain(
      "machine.takeover.onReturn",
    )
    expect(w.findAll('[data-test="history-takeover"]')).toHaveLength(1)
  })

  it.each(["history", "cancel"])("a workspace %s choice resumes nothing", async (action) => {
    api.preflightResume.mockResolvedValue({
      ready: false,
      gaps: [{ gap_id: "path:gone", saved_pwd: "/gone" }],
    })
    uninstall = installWorkspaceResumeResolver(() => Promise.resolve({ action }))
    const history = vi.fn()
    window.addEventListener("kt:open-saved-session-history", history)
    const tabs = useTabsStore()
    const openSurface = vi.spyOn(tabs, "openSurface")
    const w = mountPage()
    await flushPromises()
    await row(w, "saved").find('[data-test="history-resume"]').trigger("click")
    await flushPromises()
    window.removeEventListener("kt:open-saved-session-history", history)
    expect(api.resume).not.toHaveBeenCalled()
    expect(openSurface).not.toHaveBeenCalled()
    expect(instances.fetchAll).not.toHaveBeenCalled()
    expect(messages.success).not.toHaveBeenCalled()
    expect(history).toHaveBeenCalledTimes(action === "history" ? 1 : 0)
    expect(row(w, "saved").find('[data-test="history-resume"]').element.disabled).toBe(false)
  })

  it("reports a failed resume and frees the row", async () => {
    api.resume.mockRejectedValue({ response: { data: { detail: "boom" } } })
    const w = mountPage()
    await flushPromises()
    await row(w, "saved").find('[data-test="history-resume"]').trigger("click")
    await flushPromises()
    expect(messages.error.mock.lastCall[0].message).toBe("sessions.resumeFailed")
    expect(row(w, "saved").find('[data-test="history-resume"]').element.disabled).toBe(false)
  })
})

describe("HistoryPage: finding sessions", () => {
  it("sends search and sort together, never a session kind, and drops older replies", async () => {
    vi.useFakeTimers()
    let resolveOld
    api.list.mockReturnValueOnce(new Promise((resolve) => (resolveOld = resolve)))
    const w = mountPage()
    expect(w.find('[data-test^="history-type-"]').exists()).toBe(false)
    await w.find('[data-test="history-sort-created_at"]').trigger("click")
    await w.find('[data-test="history-search"]').setValue("recent")
    resolveOld({ sessions: [{ name: "stale" }], total: 1 })
    await flushPromises()
    expect(w.text()).not.toContain("stale")
    api.list.mockResolvedValue({
      sessions: [{ name: "file-key", terrarium_name: "My project", preview: "recent work" }],
      total: 1,
    })
    await vi.advanceTimersByTimeAsync(300)
    await flushPromises()
    expect(api.list).toHaveBeenLastCalledWith({
      limit: 30,
      offset: 0,
      search: "recent",
      refresh: false,
      sort: "created_at",
      studio: false,
    })
    expect(w.text()).toContain("My project")
    expect(w.text()).not.toContain("file-key")
    expect(w.text()).toContain("recent work")
    w.unmount()
  })

  it("pages through results, rescans on refresh, and says when nothing matches", async () => {
    api.list.mockResolvedValueOnce({ sessions: [{ name: "first" }], total: 70 })
    const w = mountPage()
    await flushPromises()
    api.list.mockResolvedValueOnce({ sessions: [{ name: "second" }], total: 70 })
    await w.find('[data-test="history-next"]').trigger("click")
    await flushPromises()
    expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ offset: 30 }))
    expect(w.text()).toContain("second")
    api.list.mockResolvedValueOnce({ sessions: [], total: 0 })
    await w.find('[data-test="history-sort-created_at"]').trigger("click")
    await flushPromises()
    expect(api.list).toHaveBeenLastCalledWith(
      expect.objectContaining({ offset: 0, sort: "created_at" }),
    )
    expect(w.find('[data-test="history-empty"]').text()).toContain("sessions.noSaved")
    api.list.mockResolvedValueOnce({ sessions: [], total: 0 })
    vi.useFakeTimers()
    await w.find('[data-test="history-search"]').setValue("zzz")
    await vi.advanceTimersByTimeAsync(300)
    await flushPromises()
    vi.useRealTimers()
    expect(w.find('[data-test="history-empty"]').text()).toContain("sessions.noMatch")
    await w.find('[data-test="history-refresh"]').trigger("click")
    await flushPromises()
    expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ refresh: true }))
  })

  it("shows a failed listing with retry", async () => {
    api.list.mockRejectedValueOnce(new Error("index locked"))
    const w = mountPage()
    await flushPromises()
    expect(w.find('[role="alert"]').text()).toContain("index locked")
    await w.find('[role="alert"] button').trigger("click")
    await flushPromises()
    expect(w.text()).toContain("Saved team")
  })
})

describe("HistoryPage: what each session is", () => {
  const labelled = {
    name: "pair_3d736342",
    terrarium_name: "pair",
    title: "Nightly triage",
    summary: "Triaging flaky CI",
    summary_source: "llm",
    last_user: "Retry the windows job",
    turn_count: 4,
    stop_reason: "crash",
    agents: ["a", "b"],
  }

  it("shows name, status, summary line and turns, a creature once, and a turn that failed", async () => {
    const solo = {
      agents: ["solo"],
      config_path: "/c/solo",
      summary: "Count",
      last_user: "again",
      last_turn_failed: true,
    }
    api.list.mockResolvedValue({
      sessions: [
        labelled,
        {
          name: "probe_aa11bb22",
          agents: ["probe"],
          last_user: "hello",
          open_in: { text: "open in kt run", said: {} },
        },
        { ...solo, name: "solo_1" },
        { ...solo, name: "solo_2", config_path: "/c/swe", last_user: "" },
      ],
      total: 4,
    })
    const w = mountPage()
    await flushPromises()
    const r = row(w, "pair_3d736342")
    expect(r.find('[data-test="history-label"]').text()).toBe("Nightly triage")
    expect(r.find('[data-test="history-status-crashed"]').exists()).toBe(true)
    expect(r.text()).toContain("pair")
    expect(r.find('[data-test="history-line"]').text()).toContain("Triaging flaky CI")
    expect(r.text()).toContain("lab.history.turns")
    const bare = row(w, "probe_aa11bb22")
    expect(bare.find('[data-test="history-label"]').text()).toBe("probe")
    expect(bare.text()).not.toContain("aa11bb22")
    expect(bare.find('[data-test="history-status-elsewhere"]').text()).toBe("open in kt run")
    expect(bare.find('[data-test="history-label"]').attributes("title")).toBe("probe")
    expect(bare.find('[data-test="history-line"]').text()).toBe("hello")
    const once = row(w, "solo_1")
    expect(once.text().match(/solo/g)).toHaveLength(1)
    expect(once.find('[data-test="history-members"]').exists()).toBe(false)
    expect(once.find('[data-test="history-line"]').text()).toBe("again · history.failed")
    const other = row(w, "solo_2")
    expect(other.find('[data-test="history-chip"]').text()).toBe("solo")
    expect(other.find('[data-test="history-config"]').text()).toBe("swe")
    expect(other.find('[data-test="history-line"]').text()).toBe("history.failed")
    expect(r.find('[data-test="history-failed"]').exists()).toBe(false)
  })

  it("offers for a damaged session what still works", async () => {
    api.list.mockResolvedValue({
      sessions: [
        { name: "lost", damage: "unreadable" },
        { name: "torn", damage: "repairable" },
      ],
      total: 2,
    })
    const w = mountPage()
    await flushPromises()
    const offered = (key) =>
      ["view", "download", "resume", "delete"].filter((action) =>
        row(w, key).find(`[data-test="history-${action}"]`).exists(),
      )
    expect(offered("lost")).toEqual(["download", "delete"])
    expect(offered("torn")).toEqual(["download", "resume", "delete"])
  })

  it("says only in an opened row that a session came from an older version", async () => {
    api.list.mockResolvedValue({
      sessions: [{ name: "saved", migrated_from_version: 2 }],
      total: 1,
    })
    const w = mountPage()
    await flushPromises()
    expect(w.text()).not.toContain("lab.history.migrated")
    await row(w, "saved").find('[data-test="history-expand"]').trigger("click")
    expect(row(w, "saved").text()).toContain("lab.history.migrated")
  })

  it("expands to quote the latest exchanges, and collapses again", async () => {
    api.list.mockResolvedValue({ sessions: [labelled], total: 1 })
    api.getExchanges.mockResolvedValue({
      exchanges: [
        { turn: 3, user: "Look at the board", reply: "Three red." },
        { turn: 4, user: "Retry the windows job", reply: "" },
      ],
    })
    const w = mountPage()
    await flushPromises()
    const r = () => row(w, "pair_3d736342")
    expect(r().find('[data-test="history-detail"]').exists()).toBe(false)
    await r().find('[data-test="history-expand"]').trigger("click")
    await flushPromises()
    expect(api.getExchanges).toHaveBeenCalledWith("pair_3d736342", 3)
    expect(r().find('[data-test="history-exchange-3"]').text()).toContain("Three red.")
    expect(r().find('[data-test="history-exchange-4"]').text()).toContain("lab.history.noReply")
    expect(r().find('[data-test="history-line"]').text()).toContain("lab.history.summary.llm")
    await r().find('[data-test="history-expand"]').trigger("click")
    expect(r().find('[data-test="history-detail"]').exists()).toBe(false)
  })

  it("renames, edits and regenerates the summary, then rescans", async () => {
    api.list.mockResolvedValue({ sessions: [labelled], total: 1 })
    const w = mountPage()
    await flushPromises()
    messages.prompt.mockResolvedValueOnce({ value: "Triage night" })
    await row(w, "pair_3d736342").find('[data-cmd="rename"]').trigger("click")
    await flushPromises()
    expect(messages.prompt.mock.calls[0][2]).toMatchObject({ inputValue: "Nightly triage" })
    expect(api.setTitle).toHaveBeenCalledWith("pair_3d736342", "Triage night")
    expect(messages.success).toHaveBeenCalledWith("lab.history.saved")
    expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ refresh: true }))
    messages.prompt.mockRejectedValueOnce(new Error("cancel"))
    await row(w, "pair_3d736342").find('[data-cmd="editSummary"]').trigger("click")
    await flushPromises()
    expect(api.setSummaryText).not.toHaveBeenCalled()
    messages.prompt.mockResolvedValueOnce({ value: "CI triage" })
    await row(w, "pair_3d736342").find('[data-cmd="editSummary"]').trigger("click")
    await flushPromises()
    expect(api.setSummaryText).toHaveBeenCalledWith("pair_3d736342", "CI triage")
    await row(w, "pair_3d736342").find('[data-cmd="regenerate"]').trigger("click")
    await flushPromises()
    expect(api.refreshSummary).toHaveBeenCalledWith("pair_3d736342")
    const listCalls = api.list.mock.calls.length
    const successCalls = messages.success.mock.calls.length
    api.setTitle.mockRejectedValueOnce({ response: { data: { detail: "locked" } } })
    messages.prompt.mockResolvedValueOnce({ value: "x" })
    await row(w, "pair_3d736342").find('[data-cmd="rename"]').trigger("click")
    await flushPromises()
    expect(messages.error).toHaveBeenCalledWith("locked")
    expect(messages.success).toHaveBeenCalledTimes(successCalls)
    expect(api.list).toHaveBeenCalledTimes(listCalls)
  })
})

describe("HistoryPage: row actions", () => {
  it("views a session, builds embeddings, and deletes only after confirmation", async () => {
    const tabs = useTabsStore()
    const openTab = vi.spyOn(tabs, "openTab")
    api.list.mockResolvedValue({
      sessions: [{ name: "saved", terrarium_name: "Saved team" }],
      total: 1,
    })
    const w = mountPage()
    await flushPromises()
    await row(w, "saved").find('[data-test="history-view"]').trigger("click")
    expect(openTab).toHaveBeenCalledWith({
      kind: "session-viewer",
      id: "session:saved",
      name: "saved",
      config_name: "Saved team",
    })
    await row(w, "saved").find('[data-cmd="buildEmbeddings"]').trigger("click")
    expect(w.find('[data-test="build"]').attributes("data-session")).toBe("saved")
    messages.confirm.mockRejectedValueOnce(new Error("cancel"))
    await row(w, "saved").find('[data-cmd="delete"]').trigger("click")
    await vi.dynamicImportSettled()
    await flushPromises()
    expect(api.delete).not.toHaveBeenCalled()
    messages.confirm.mockResolvedValueOnce()
    await row(w, "saved").find('[data-cmd="delete"]').trigger("click")
    await vi.dynamicImportSettled()
    await flushPromises()
    expect(messages.confirm.mock.lastCall[0].props.sessions).toEqual([
      { name: "saved", label: "Saved team", live: false },
    ])
    expect(api.delete).toHaveBeenCalledWith("saved", { artifacts: false })
    expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ refresh: true }))
  })
})

describe("HistoryPage: choosing several", () => {
  const some = (...names) => ({ sessions: names.map((name) => ({ name })), total: names.length })
  const picked = (w) =>
    w.findAll('[data-test="history-pick"]').map((box) => Number(box.element.checked))

  it("picks a range, deletes it after one question, and keeps picked what stayed", async () => {
    api.list.mockResolvedValue(some("a", "b", "c", "d", "e"))
    const w = mountPage()
    await flushPromises()
    expect(picked(w)).toEqual([])
    await w.find('[data-test="history-choose"]').trigger("click")
    const boxes = w.findAll('[data-test="history-pick"]')
    await boxes[1].trigger("click")
    await boxes[3].trigger("click", { shiftKey: true })
    expect(picked(w)).toEqual([0, 1, 1, 1, 0])
    await boxes[2].trigger("click")
    expect(picked(w)).toEqual([0, 1, 0, 1, 0])

    messages.confirm.mockResolvedValueOnce()
    api.deleteSeveral.mockResolvedValueOnce({
      deleted: ["b"],
      failed: [{ name: "d", error: "in use" }],
    })
    api.list.mockResolvedValue(some("a", "c", "d", "e"))
    await w.find('[data-test="history-delete-chosen"]').trigger("click")
    await vi.dynamicImportSettled()
    await flushPromises()
    expect(messages.confirm).toHaveBeenCalledTimes(1)
    expect(api.deleteSeveral.mock.calls.map(([names]) => names)).toEqual([["b", "d"]])
    expect(row(w, "b").exists()).toBe(false)
    expect(picked(w)).toEqual([0, 0, 1, 0])

    await w.find('[data-test="history"]').trigger("keydown", { key: "Escape" })
    expect(picked(w)).toEqual([])
  })
})

describe("HistoryPage: projects", () => {
  const page = {
    sessions: [
      { name: "a1", title: "A one", pwd: "/work/app", project: { id: "p-app", name: "app" } },
      { name: "loose", title: "Loose", pwd: "/tmp/x", project: null },
      { name: "l1", title: "L one", pwd: "/work/lib/src", project: { id: "p-lib", name: "lib" } },
      { name: "a2", title: "A two", pwd: "/work/app/sub", project: { id: "p-app", name: "app" } },
    ],
    total: 4,
  }

  function openHistory(spec = {}) {
    const tabs = useTabsStore()
    tabs.openTab({ kind: "saved-sessions", id: "saved-sessions", ...spec })
    return tabs
  }

  it("filters by project, keeps the filter on the tab, and offers every project plus No project", async () => {
    api.list.mockResolvedValue(page)
    const tabs = openHistory()
    const w = mountPage({ tab: tabs.byId["saved-sessions"] })
    await flushPromises()
    expect(api.list).toHaveBeenLastCalledWith(
      expect.not.objectContaining({ project: expect.anything() }),
    )
    const options = w
      .findAll('[data-test="history-project"] option')
      .map((o) => o.attributes("value"))
    expect(options).toEqual(["", "p-app", "p-lib", "none"])
    await w.find('[data-test="history-project"]').setValue("p-lib")
    await flushPromises()
    expect(api.list).toHaveBeenLastCalledWith(
      expect.objectContaining({ project: "p-lib", offset: 0 }),
    )
    expect(tabs.byId["saved-sessions"].project).toBe("p-lib")
    expect(tabs.serializeToStorage().tabs.find((t) => t.id === "saved-sessions").project).toBe(
      "p-lib",
    )
    await w.find('[data-test="history-project"]').setValue("none")
    await flushPromises()
    expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ project: "none" }))
    await w.find('[data-test="history-project"]').setValue("")
    await flushPromises()
    expect(api.list).toHaveBeenLastCalledWith(
      expect.not.objectContaining({ project: expect.anything() }),
    )
  })

  it("lands filtered from the sidebar, follows a later Show all, and restores after a reload", async () => {
    api.list.mockResolvedValue(page)
    const tabs = openHistory({ project: "p-app" })
    const w = mountPage({ tab: tabs.byId["saved-sessions"] })
    await flushPromises()
    expect(api.list).toHaveBeenCalledTimes(1)
    expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ project: "p-app" }))
    openHistory({ project: "p-lib" })
    await flushPromises()
    expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ project: "p-lib" }))
    expect(w.find('[data-test="history-project"]').element.value).toBe("p-lib")
    w.unmount()

    const snapshot = JSON.parse(JSON.stringify(tabs.serializeToStorage()))
    setActivePinia(createPinia())
    const restored = useTabsStore()
    restored.loadFromStorage(snapshot)
    api.list.mockClear()
    mountPage({ tab: restored.byId["saved-sessions"] })
    await flushPromises()
    expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ project: "p-lib" }))
  })

  it("names an unknown filtered project from its rows", async () => {
    api.list.mockResolvedValue({
      sessions: [{ name: "h1", project: { id: "p-hidden", name: "secret" } }],
      total: 1,
    })
    const tabs = openHistory({ project: "p-hidden" })
    const w = mountPage({ tab: tabs.byId["saved-sessions"] })
    await flushPromises()
    const option = w.find('[data-test="history-project"] option[value="p-hidden"]')
    expect(option.text()).toBe("secret")
    expect(w.find('[data-test="history-empty"]').exists()).toBe(false)
  })

  it("says a filtered project is empty instead of the no-sessions hint", async () => {
    api.list.mockResolvedValue({ sessions: [], total: 0 })
    const tabs = openHistory({ project: "p-app" })
    const w = mountPage({ tab: tabs.byId["saved-sessions"] })
    await flushPromises()
    expect(w.find('[data-test="history-empty"]').text()).toContain("lab.history.projectEmpty")
    expect(w.find('[data-test="history-empty"]').text()).not.toContain("sessions.noSavedHint")
  })

  it("groups the current page under project headings, keeps paging, and remembers the toggle", async () => {
    api.list.mockResolvedValue({ ...page, total: 64 })
    const tabs = openHistory()
    const w = mountPage({ tab: tabs.byId["saved-sessions"] })
    await flushPromises()
    expect(w.find('[data-test^="history-group-"]').exists()).toBe(false)
    const flat = w.findAll('[data-test^="history-row-"]').map((r) => r.attributes("data-test"))
    expect(flat).toEqual([
      "history-row-a1",
      "history-row-loose",
      "history-row-l1",
      "history-row-a2",
    ])
    await w.find('[data-test="history-group"]').trigger("click")
    expect(tabs.byId["saved-sessions"].groupByProject).toBe(true)
    const order = w
      .findAll('[data-test^="history-group-"], [data-test^="history-row-"]')
      .map((r) => r.attributes("data-test"))
    expect(order).toEqual([
      "history-group-p-app",
      "history-row-a1",
      "history-row-a2",
      "history-group-none",
      "history-row-loose",
      "history-group-p-lib",
      "history-row-l1",
    ])
    expect(w.find('[data-test="history-group-p-app"]').text()).toContain("2")
    expect(w.find('[data-test="history-group-none"]').text()).toContain("lab.history.noProject")
    const calls = api.list.mock.calls.length
    expect(calls).toBe(1)
    await w.find('[data-test="history-next"]').trigger("click")
    await flushPromises()
    expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ offset: 30, limit: 30 }))
    expect(w.find('[data-test="history-group-p-app"]').exists()).toBe(true)
  })

  it("shows each row's project as a chip that filters by it, and the folder name without one", async () => {
    api.list.mockResolvedValue(page)
    const tabs = openHistory()
    const w = mountPage({ tab: tabs.byId["saved-sessions"] })
    await flushPromises()
    const chip = row(w, "a2").find('[data-test="history-project-chip"]')
    expect(chip.text()).toBe("app")
    expect(chip.attributes("title")).toBe("/work/app/sub")
    expect(row(w, "loose").find('[data-test="history-project-chip"]').exists()).toBe(false)
    expect(row(w, "loose").text()).toContain("x")
    await chip.trigger("click")
    await flushPromises()
    expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ project: "p-app" }))
    expect(tabs.byId["saved-sessions"].project).toBe("p-app")
  })
})
