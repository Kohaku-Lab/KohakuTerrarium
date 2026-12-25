import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const api = vi.hoisted(() => ({
  list: vi.fn(),
  choices: vi.fn(async () => ({ oldest: "", creatures: [{ name: "lead" }, { name: "bob" }] })),
  listOpen: vi.fn(async () => []),
  delete: vi.fn(),
  deleteSeveral: vi.fn(),
  setTitle: vi.fn(),
  setMarks: vi.fn(),
}))
const messages = vi.hoisted(() => ({
  success: vi.fn(),
  error: vi.fn(),
  confirm: vi.fn(),
  prompt: vi.fn(),
}))
vi.mock("@/platform/api/api", () => ({
  attachAPI: {},
  terrariumAPI: {},
  sessionAPI: api,
  projectsAPI: {
    list: vi.fn(async () => ({
      projects: [
        { id: "p-app", name: "app", session_count: 23 },
        { id: "p-far", name: "app", session_count: 1, node: "desk" },
      ],
      unassigned: { session_count: 4 },
    })),
  },
}))
vi.mock("element-plus", () => ({
  ElMessage: messages,
  ElMessageBox: { confirm: messages.confirm, prompt: messages.prompt },
}))
vi.mock("@/features/history/search/BuildEmbeddingsModal.vue", () => ({
  default: { props: ["sessionName"], template: "<div data-test='build'>{{ sessionName }}</div>" },
}))
const items = vi.hoisted(() => ({ value: [] }))
const openCreature = vi.hoisted(() => vi.fn(async () => true))
vi.mock("@/features/waiting/useWaiting", () => ({ useWaiting: () => ({ items, all: items }) }))

import HistoryTouch from "./HistoryTouch.vue"
import { useClusterStore } from "@/state/machines/cluster"
import { openStudioWith } from "@/state/tabs/studioDoor"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useInstancesStore } from "@/state/sessions/instances"
import { useTabsStore } from "@/state/tabs/tabs"
import { _resetShellKindForTests } from "@/platform/device/useShellKind"

const session = (name, over = {}) => ({
  name,
  title: `title ${name}`,
  summary: `about ${name}`,
  agents: ["lead"],
  last_active: new Date().toISOString(),
  ...over,
})
const many = (from, count) => Array.from({ length: count }, (_, i) => session(`s${from + i}`))
const body = (test) => document.body.querySelector(`[data-test="${test}"]`)
const press = async (test) => {
  body(test).click()
  await vi.dynamicImportSettled()
  await flushPromises()
}

let w
let tab
function mountPage() {
  w = mount(HistoryTouch, { attachTo: document.body, props: { tab } })
  return flushPromises()
}
const row = (key) => w.get(`[data-test="history-row-${key}"]`)
const under = (key) => row(key).get('[data-test="history-under"]').text().replace(/\s+/g, " ")

/** jsdom lays nothing out: here every row is 100 px high, in a window of 600. */
function measure() {
  const el = w.get('[data-test="history-list"]').element
  Object.defineProperty(el, "clientHeight", { value: 600 })
  Object.defineProperty(el, "scrollHeight", {
    get: () => el.querySelectorAll('[data-test^="history-row-"]').length * 100,
  })
  return el
}

beforeEach(() => {
  openStudioWith({ openCreature })
  setActivePinia(createPinia())
  vi.clearAllMocks()
  items.value = []
  const tabs = useTabsStore()
  tabs.openTab({ kind: "saved-sessions", id: "saved-sessions" })
  tab = tabs.byId["saved-sessions"]
  vi.spyOn(useInstancesStore(), "fetchAll").mockResolvedValue()
  api.list.mockResolvedValue({ sessions: [session("one")], total: 1 })
})
afterEach(() => {
  w?.unmount()
  document.body.innerHTML = ""
})

describe("a project in which a team of another one works", () => {
  it("is called empty only when the team is gone", async () => {
    api.list.mockResolvedValue({ sessions: [], total: 0 })
    tab.project = "p-far"
    const conversations = useConversationsStore()
    vi.spyOn(conversations, "fetchAll").mockResolvedValue()
    conversations.rows = [{ id: "c1", saved_name: "team", creatures: [], also_in: ["p-far"] }]
    await mountPage()
    expect(w.find('[data-test="team-here-team"]').exists()).toBe(true)
    expect(w.find('[data-test="history-empty"]').exists()).toBe(false)
    conversations.rows = []
    await flushPromises()
    expect(w.find('[data-test="history-empty"]').exists()).toBe(true)
  })
})

describe("a row of the History list", () => {
  it("says what a session that runs is about, which the list learns only when asked", async () => {
    useConversationsStore().rows = [
      { saved_name: "runs", runtime_id: "g1", is_live: true, creatures: [] },
    ]
    vi.spyOn(useConversationsStore(), "fetchAll").mockResolvedValue()
    const known = { title: "", config_path: "solo" }
    api.list.mockImplementation(async ({ refresh }) => ({
      sessions: [session("runs", { ...known, summary: refresh ? "Rename variables" : "" })],
      total: 1,
    }))
    await mountPage()
    expect(row("runs").get('[data-test="history-headline"]').text()).toBe("Rename variables")
  })

  it("leads with the name the user gave, once, and says below what it is about", async () => {
    api.list.mockResolvedValue({
      sessions: [
        session("one", { project: { id: "p-app", name: "app" } }),
        session("bare", { summary: "", title: "brave-otter", preview: "Plot the rain of May" }),
      ],
      total: 2,
    })
    await mountPage()
    expect(row("one").get('[data-test="history-headline"]').text()).toBe("title one")
    expect(row("one").get('[data-test="history-asked"]').text()).toBe("about one")
    expect(
      row("one")
        .text()
        .match(/title one/g),
    ).toHaveLength(1)
    expect(under("one")).toMatch(/ · app$/)
    expect(
      row("bare")
        .text()
        .match(/brave-otter/g),
    ).toHaveLength(1)
    expect(row("bare").get('[data-test="history-headline"]').text()).toBe("brave-otter")
    expect(row("bare").get('[data-test="history-asked"]').text()).toBe("Plot the rain of May")
    expect(row("one").text()).not.toContain("creature")
    expect(row("one").get('[role="img"]').attributes("aria-label")).toBe("1 creature")
  })

  it("says who waits for an answer, on which machine a session is, and which one is away", async () => {
    api.list.mockResolvedValue({
      sessions: [
        session("asks", { node_id: "desk" }),
        session("gone", { node_id: "laptop", stop_reason: "away" }),
        session("part", { kept_from: "laptop" }),
        session("cut", { stop_reason: "crash" }),
        session("open"),
      ],
      total: 5,
    })
    useConversationsStore().rows = [
      { saved_name: "asks", runtime_id: "g1", is_live: true, node_id: "desk", creatures: [] },
      { saved_name: "open", runtime_id: "g2", is_live: true, creatures: [] },
    ]
    items.value = [
      {
        key: "k",
        sessionId: "g1",
        who: "lead",
        message: null,
        asked: { tool: "bash", text: "ls" },
      },
      { key: "l", sessionId: "g2", who: "lead", asked: { text: "Blue?", wait: false } },
    ]
    await mountPage()
    expect(row("asks").get('[data-test="history-waits"]').text()).toBe("lead · bash: ls")
    expect(row("asks").find('[data-test="history-status-running"]').exists()).toBe(false)
    expect(row("asks").find('[role="img"] .i-carbon-help').exists()).toBe(true)
    expect(row("open").get('[data-test="history-left"]').text()).toContain("Blue?")
    expect(row("open").find('[data-test="history-waits"]').exists()).toBe(false)
    expect(under("asks")).toContain("on desk")
    expect(row("gone").find('[data-test="history-status-away"]').exists()).toBe(true)
    expect(under("gone")).toContain("on laptop")
    expect(under("part")).toContain("kept from laptop")
    expect(row("cut").get('[data-test="history-status-crashed"]').text()).toBe("Interrupted")
  })

  it("opens the chat of a running session and only reads a saved one", async () => {
    api.list.mockResolvedValue({ sessions: [session("runs"), session("rests")], total: 2 })
    const conversations = useConversationsStore()
    conversations.rows = [{ saved_name: "runs", runtime_id: "g1", is_live: true, creatures: [] }]
    const openSurface = vi.spyOn(conversations, "openSurface").mockResolvedValue("g1")
    const tabs = useTabsStore()
    const openTab = vi.spyOn(tabs, "openTab").mockImplementation(() => {})
    const create = vi.spyOn(tabs, "createSession")
    await mountPage()
    await row("runs").get('[data-test="history-open"]').trigger("click")
    await flushPromises()
    expect(openSurface).toHaveBeenCalledWith(expect.objectContaining({ runtime_id: "g1" }), "chat")
    expect(openTab).not.toHaveBeenCalled()
    await row("rests").get('[data-test="history-open"]').trigger("click")
    expect(openTab).toHaveBeenCalledWith(
      expect.objectContaining({ kind: "session-viewer", name: "rests" }),
    )
    expect(create).not.toHaveBeenCalled()
  })

  it("shows on a tap what can be done with a session that cannot be read", async () => {
    api.list.mockResolvedValue({
      sessions: [session("lost", { damage: "unreadable" })],
      total: 1,
    })
    const openTab = vi.spyOn(useTabsStore(), "openTab")
    await mountPage()
    await row("lost").get('[data-test="history-open"]').trigger("click")
    await flushPromises()
    expect(openTab).not.toHaveBeenCalled()
    expect(body("history-act-download")).not.toBeNull()
    expect(body("history-act-delete")).not.toBeNull()
    expect(body("history-resume")).toBeNull()
  })

  it("opens its actions on a held finger, without the tap that ends it", async () => {
    vi.useFakeTimers()
    const openTab = vi.spyOn(useTabsStore(), "openTab")
    await mountPage()
    const button = row("one").get('[data-test="history-open"]')
    await button.trigger("pointerdown", { clientX: 5, clientY: 5 })
    vi.advanceTimersByTime(600)
    await button.trigger("click")
    vi.useRealTimers()
    expect(body("history-actions-sheet")).not.toBeNull()
    expect(openTab).not.toHaveBeenCalled()
  })
})

describe("the actions behind the three dots", () => {
  const more = async (key) => {
    await row(key).get('[data-test="history-more"]').trigger("click")
    // The sheet drops the rest of the tap that opened it.
    await flushPromises()
  }

  it("shows the last exchange, resumes, and stays until the session is there", async () => {
    api.list.mockResolvedValue({
      sessions: [
        session("one", {
          last_user: "Which **one**?",
          last_reply: "The file.",
          stop_reason: "crash",
          turn_count: 12,
        }),
      ],
      total: 1,
    })
    let done
    const create = vi
      .spyOn(useTabsStore(), "createSession")
      .mockReturnValue(new Promise((resolve) => (done = resolve)))
    await mountPage()
    await more("one")
    expect(body("history-last").textContent).toContain("Which one?")
    expect(body("history-last").textContent).toContain("The file.")
    expect(body("history-about").textContent).toContain("12 turns")
    expect(body("history-note").textContent).toContain("went down")
    await press("history-resume")
    expect(create).toHaveBeenCalledWith(
      expect.objectContaining({ sessionName: "one", attachMode: "chat", onNode: "_host" }),
    )
    expect(body("history-resume").disabled).toBe(true)
    done("g")
    await flushPromises()
    expect(body("history-actions-sheet")).toBeNull()
  })

  it.each([
    ["in Studio on a tablet", 1024, 1],
    ["as a conversation on a phone, which has no Studio", 390, 0],
  ])("goes on with a creature that is being raised %s", async (_, width, inStudio) => {
    vi.stubGlobal("matchMedia", () => ({ matches: true, addEventListener: () => {} }))
    vi.stubGlobal("innerWidth", width)
    _resetShellKindForTests()
    const studio = { creature: "tea", folder: "/w/creatures/tea", part: "trial", now: true }
    api.list.mockResolvedValue({ sessions: [session("one", { studio })], total: 1 })
    const create = vi.spyOn(useTabsStore(), "createSession").mockResolvedValue("g")
    await mountPage()
    await more("one")
    await press("history-resume")
    vi.unstubAllGlobals()
    _resetShellKindForTests()
    expect(openCreature.mock.calls).toEqual(inStudio ? [[{ workspace: "/w", name: "tea" }]] : [])
    expect(create).toHaveBeenCalledTimes(1 - inStudio)
  })

  it("renames, builds the search index and deletes, each without the sheet", async () => {
    await mountPage()
    await more("one")
    messages.prompt.mockResolvedValueOnce({ value: "Night work" })
    await press("history-act-rename")
    expect(body("history-actions-sheet")).toBeNull()
    expect(api.setTitle).toHaveBeenCalledWith("one", "Night work")
    expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ refresh: true }))
    await more("one")
    await press("history-act-buildEmbeddings")
    expect(body("build").textContent).toBe("one")
    await more("one")
    messages.confirm.mockResolvedValueOnce()
    api.list.mockResolvedValue({ sessions: [], total: 0 })
    await press("history-act-delete")
    expect(api.delete).toHaveBeenCalledWith("one", { artifacts: false })
    expect(w.find('[data-test="history-row-one"]').exists()).toBe(false)
    expect(body("history-empty").textContent).toContain("No saved sessions")
  })
})

describe("order and filter", () => {
  const filter = async () => {
    await w.get('[data-test="history-filter"]').trigger("click")
    await flushPromises()
  }

  it("filters by project from the sheet, says so beside the search, and offers the way back", async () => {
    await mountPage()
    await filter()
    expect(body("history-project-all").textContent).toContain("1")
    expect(body("history-project-p-app").textContent).toContain("23")
    expect(body("history-project-p-far").textContent).toContain("on desk")
    expect(body("history-project-none").textContent).toContain("4")
    expect(body("history-resume-on-last")).toBeNull()
    api.list.mockResolvedValue({ sessions: [], total: 0 })
    await press("history-project-p-app")
    expect(body("history-filter-sheet")).toBeNull()
    expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ project: "p-app" }))
    expect(useTabsStore().byId["saved-sessions"].project).toBe("p-app")
    expect(w.get('[data-test="history-search"]').attributes("placeholder")).toBe("Search in app")
    expect(w.get('[data-test="history-filter"]').attributes("aria-label")).toContain("app")
    await press("history-everywhere")
    expect(api.list.mock.lastCall[0]).not.toHaveProperty("project")
  })

  it("narrows to a creature, and deletes the rows that were tapped", async () => {
    api.list.mockResolvedValue({ sessions: many(0, 3), total: 3 })
    await mountPage()
    await filter()
    const creature = body("history-creature")
    creature.value = "bob"
    creature.dispatchEvent(new Event("change"))
    await flushPromises()
    expect(api.list.mock.lastCall[0]).toMatchObject({ creature: "bob" })
    expect(w.get('[data-test="history-filter"]').attributes("aria-label")).toContain("bob")
    await press("history-choose")
    for (const key of ["s0", "s2"])
      await row(key).get('[data-test="history-open"]').trigger("click")
    messages.confirm.mockResolvedValueOnce()
    api.deleteSeveral.mockResolvedValue({ deleted: ["s0", "s2"], failed: [] })
    api.list.mockResolvedValue({ sessions: many(1, 1), total: 1 })
    await press("history-delete-chosen")
    expect(api.deleteSeveral.mock.calls.map(([names]) => names)).toEqual([["s0", "s2"]])
    expect(w.find('[data-test="history-choosing"]').exists()).toBe(false)
    expect(w.findAll('[data-test="history-open"]')).toHaveLength(1)
  })

  it("puts the rows that were tapped away, and shows them again from the sheet", async () => {
    api.list.mockResolvedValue({ sessions: many(0, 3), total: 3, hidden: 0 })
    await mountPage()
    await filter()
    await press("history-choose")
    await row("s1").get('[data-test="history-open"]').trigger("click")
    api.setMarks.mockResolvedValue({ pinned: ["s2"], hidden: ["s1"] })
    api.list.mockResolvedValue({
      sessions: [2, 0].map((i) => session(`s${i}`)),
      total: 2,
      hidden: 1,
    })
    await press("history-hide-chosen")
    expect(api.setMarks).toHaveBeenCalledWith(["s1"], { hidden: true })
    const shown = () =>
      w.findAll('[data-test^="history-row-"]').map((r) => r.attributes("data-test"))
    expect(shown()).toEqual(["history-row-s2", "history-row-s0"])
    expect(w.findAll('[data-test="history-heading"]').map((h) => h.text())).toEqual([
      "Pinned",
      "Today",
    ])

    await filter()
    api.list.mockResolvedValue({ sessions: [2, 0, 1].map((i) => session(`s${i}`)), total: 3 })
    await press("history-show-hidden")
    expect(api.list.mock.lastCall[0]).toMatchObject({ hidden: true })
    expect(under("s1")).toContain("Hidden")
    expect(under("s0")).not.toContain("Hidden")
  })

  it("resumes on the machine picked there, and reads the whole list for headings by project", async () => {
    const cluster = useClusterStore()
    cluster.sites = [
      { nodeId: "_host", isHost: true },
      { nodeId: "desk", isHost: false },
    ]
    cluster.mode = "lab-host"
    api.list.mockResolvedValue({ sessions: many(0, 30), total: 70 })
    const create = vi.spyOn(useTabsStore(), "createSession").mockResolvedValue("g")
    w = mount(HistoryTouch, { attachTo: document.body, props: { tab } })
    measure()
    await flushPromises()
    await filter()
    await press("history-resume-on-desk")
    await press("history-group")
    expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ limit: 500, offset: 0 }))
    expect(w.findAll('[data-test="history-heading"]').map((h) => h.text())).toEqual(["No project"])
    await press("sheet-close")
    await row("s0").get('[data-test="history-more"]').trigger("click")
    await press("history-resume")
    expect(create).toHaveBeenCalledWith(expect.objectContaining({ onNode: "desk" }))
  })
})

describe("the list", () => {
  it("grows at its end, without a session twice, and stops at a failure until asked", async () => {
    api.list.mockResolvedValueOnce({ sessions: many(0, 30), total: 62 })
    w = mount(HistoryTouch, { attachTo: document.body, props: { tab } })
    const el = measure()
    await flushPromises()
    expect(api.list).toHaveBeenCalledTimes(1)
    // One session was saved meanwhile, so the next page begins with a known one.
    api.list.mockResolvedValueOnce({ sessions: many(29, 30), total: 63 })
    el.scrollTop = 2000
    await w.get('[data-test="history-list"]').trigger("scroll")
    await flushPromises()
    expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ offset: 30, limit: 30 }))
    expect(w.findAll('[data-test^="history-row-"]')).toHaveLength(59)

    api.list.mockRejectedValueOnce(new Error("index locked"))
    el.scrollTop = 5000
    await w.get('[data-test="history-list"]').trigger("scroll")
    await flushPromises()
    const calls = api.list.mock.calls.length
    await w.get('[data-test="history-list"]').trigger("scroll")
    expect(api.list).toHaveBeenCalledTimes(calls)
    expect(w.get('[data-test="history-foot"]').text()).toContain("index locked")
    api.list.mockResolvedValueOnce({ sessions: many(59, 3), total: 63 })
    await press("history-more-again")
    expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ offset: 60 }))
    await w.get('[data-test="history-list"]').trigger("scroll")
    await flushPromises()
    expect(w.findAll('[data-test^="history-row-"]')).toHaveLength(62)
    expect(w.get('[data-test="history-foot"]').text()).toBe("")
  })

  it("is read again as far as it is shown, and once more when a session starts or ends", async () => {
    api.list.mockResolvedValueOnce({ sessions: many(0, 30), total: 90 })
    api.list.mockResolvedValueOnce({ sessions: many(30, 30), total: 90 })
    w = mount(HistoryTouch, { attachTo: document.body, props: { tab } })
    const el = measure()
    await flushPromises()
    el.scrollTop = 2000
    await w.get('[data-test="history-list"]').trigger("scroll")
    await flushPromises()
    api.list.mockResolvedValue({ sessions: many(0, 60), total: 90 })
    await w.get('[data-test="history-filter"]').trigger("click")
    await press("history-refresh")
    expect(api.list).toHaveBeenLastCalledWith(
      expect.objectContaining({ offset: 0, limit: 60, refresh: true }),
    )
    const calls = api.list.mock.calls.length
    useConversationsStore().rows = [
      { saved_name: "s3", runtime_id: "g", is_live: true, creatures: [] },
    ]
    await flushPromises()
    expect(api.list).toHaveBeenCalledTimes(calls + 1)
    expect(row("s3").find('[data-test="history-status-running"]').exists()).toBe(true)
  })

  it("is found as it was left, but not under another project", async () => {
    api.list.mockResolvedValue({ sessions: many(0, 30), total: 30 })
    await mountPage()
    vi.useFakeTimers()
    await w.get('[data-test="history-search"]').setValue("about")
    await vi.advanceTimersByTimeAsync(300)
    vi.useRealTimers()
    measure().scrollTop = 900
    await w.get('[data-test="history-list"]').trigger("scroll")
    w.unmount()

    api.list.mockReturnValue(new Promise(() => {}))
    await mountPage()
    expect(w.findAll('[data-test^="history-row-"]')).toHaveLength(30)
    expect(w.get('[data-test="history-list"]').element.scrollTop).toBe(900)
    expect(w.get('[data-test="history-search"]').element.value).toBe("about")
    expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ search: "about" }))
    w.unmount()

    tab = { ...tab, project: "p-app" }
    await mountPage()
    expect(w.findAll('[data-test^="history-row-"]')).toHaveLength(0)
    expect(w.get('[data-test="history-search"]').element.value).toBe("")
  })

  it("keeps its rows when a refresh fails, and says why", async () => {
    await mountPage()
    api.list.mockRejectedValue(new Error("index locked"))
    await w.get('[data-test="history-filter"]').trigger("click")
    await press("history-refresh")
    expect(w.get('[data-test="history-error"]').text()).toContain("index locked")
    expect(row("one").exists()).toBe(true)
  })

  it("does the refresh that was asked for although a session starts meanwhile", async () => {
    await mountPage()
    let answer
    api.list.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)))
    await w.get('[data-test="history-filter"]').trigger("click")
    await press("history-refresh")
    const start = async (names) => {
      useConversationsStore().rows = names.map((name) => ({
        saved_name: name,
        runtime_id: name,
        is_live: true,
        creatures: [],
      }))
      await flushPromises()
    }
    const asked = () => api.list.mock.calls.at(-1)[0].refresh
    api.list.mockRejectedValueOnce(new Error("index locked"))
    await start(["one"])
    expect(asked()).toBe(true)
    answer({ sessions: [], total: 0 })
    await flushPromises()
    expect(w.get('[data-test="history-error"]').text()).toContain("index locked")
    expect(row("one").exists()).toBe(true)

    await start([])
    expect(asked()).toBe(true)
    expect(w.find('[data-test="history-error"]').exists()).toBe(false)
    await start(["one"])
    expect(asked()).toBe(false)
  })
})
