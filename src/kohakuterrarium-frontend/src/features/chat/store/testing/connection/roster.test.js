import { beforeEach, describe, expect, it, vi } from "vitest"

import { sessionAPI, terrariumAPI } from "@/platform/api/api"
import { useInstancesStore } from "@/state/sessions/instances"
import { answerHistory, openChat, useFreshChat } from "../openChat"

useFreshChat()

const peer = (name, more = {}) => ({
  ...{ name, creature_id: name, is_privileged: false, running: true },
  ...more,
})

describe("a session that is opened", () => {
  let chat
  let addresses
  beforeEach(() => {
    addresses = []
    class FakeWebSocket {
      static OPEN = 1
      constructor(url) {
        this.readyState = 1
        addresses.push(url)
      }
      send() {}
      close() {}
    }
    vi.stubGlobal("WebSocket", FakeWebSocket)
    chat = openChat()
  })

  async function open(session_id, creatures, more = {}) {
    chat.resetForRouteSwitch()
    const answer = { session_id, name: session_id, creatures, channels: [], ...more }
    vi.spyOn(sessionAPI, "getActive").mockResolvedValueOnce(answer)
    chat.initForInstance(await useInstancesStore().fetchOne(session_id))
    return addresses.at(-1)
  }

  it("speaks with a creature that exists, with or without a root", async () => {
    const history = answerHistory([], { messages: [] })
    // A resumed recipe without `root:` as older servers report it.
    const channels = [{ name: "ch-0576" }, { name: "ch-1234" }]
    const more = { has_root: true, channels }
    const at = await open("peers", [peer("ch-0576"), peer("ch-1234")], more)
    chat._ws.onopen()
    await vi.waitFor(() => expect(history).toHaveBeenCalled())
    expect(chat.tabs).toEqual(["ch-0576"])
    expect(chat.activeTab).toBe("ch-0576")
    expect(at).toContain("/ws/sessions/peers/creatures/ch-0576/chat")
    expect(chat.modelByTab.root).toBeUndefined()
    chat.openTab("ch-1234")
    expect(chat.terrariumTarget).toBe("ch-1234")
    expect(history.mock.calls.map((call) => call[1])).not.toContain("root")

    const root = peer("root", { is_privileged: true, llm_name: "p/root" })
    expect(await open("rooted", [peer("gamma"), root], { has_root: true })).toContain(
      "/ws/sessions/rooted/creatures/root/chat",
    )
    expect(chat.tabs[0]).toBe("root")
    expect(chat.modelByTab.root.llmName).toBe("p/root")

    // Without a root the one the server names leads, wherever it stands in the list.
    const led = [
      peer("aide"),
      peer("boss", { is_privileged: true, is_root: false }),
      peer("chief", { is_privileged: true, is_root: true }),
    ]
    expect(await open("led", led)).toContain("/led/creatures/chief/chat")
    expect(chat.activeTab).toBe("chief")
  })

  it("knows the model of every creature and what it can do, root under both names", async () => {
    await open(
      "known",
      [
        peer("chief", {
          ...{ is_privileged: true, is_root: true, llm_name: "openai/gpt-5", model: "gpt-5" },
          ...{ max_context: 100000, context_window: 400000, compact_threshold: 80000 },
          capabilities: { history_edit: true },
        }),
        peer("bob", { llm_name: "other/m", capabilities: { history_edit: false } }),
        peer("legacy"),
      ],
      { has_root: true },
    )
    for (const name of ["chief", "root"]) {
      expect(chat.modelByTab[name]).toMatchObject({
        llmName: "openai/gpt-5",
        compactThreshold: 80000,
        contextWindow: 400000,
      })
      expect(chat.historyEditSupported(name)).toBe(true)
    }
    expect(chat.modelByTab.bob).toMatchObject({ llmName: "other/m", contextWindow: null })
    expect(chat.historyEditSupported("bob")).toBe(false)
    // An older server says nothing of it.
    expect(chat.historyEditSupported("legacy")).toBe(true)
  })
})

describe("what a creature says of itself later", () => {
  const info = (chat, name, said) =>
    chat._handleActivity(name, { activity_type: "session_info", ...said })

  it("takes the name of the model away with another model that has none, for its own tab and the first", () => {
    const chat = openChat({ tabs: ["root", "bob"], activeTab: "root", _rootSourceName: "chief" })
    for (const name of ["chief", "bob"]) info(chat, name, { model: "m-1", llm_name: "acme/one" })
    info(chat, "chief", { model: "m-1" })
    expect(chat.modelDisplay).toBe("acme/one")
    info(chat, "chief", { model: "m-2" })
    expect(["chief", "root", "bob"].map((tab) => chat.modelByTab[tab].llmName)).toEqual([
      ...["", "", "acme/one"],
    ])
    expect([chat.modelDisplay, chat.sessionInfo.llmName]).toEqual(["m-2", ""])
    // Another creature's name is no stand-in either.
    info(chat, "chief", { model: "m-3", llm_name: "acme/three" })
    info(chat, "bob", { model: "m-2" })
    chat.activeTab = "bob"
    expect(chat.modelDisplay).toBe("m-2")
  })

  it("is of that creature alone; the first one also speaks for the session", () => {
    const chat = openChat({ tabs: ["alice", "bob"], activeTab: "alice" })
    chat.sessionInfo.llmName = "seed/model"
    info(chat, "bob", {
      ...{ llm_name: "openai/gpt-5", max_context: 200000, context_window: 1000000 },
      compact_threshold: 160000,
    })
    expect(chat.modelDisplay).toBe("seed/model")
    chat.activeTab = "bob"
    expect(chat.modelDisplay).toBe("openai/gpt-5")
    const limits = { compactThreshold: 160000, maxContext: 200000, contextWindow: 1000000 }
    expect(chat.activeModelInfo).toMatchObject(limits)
    // A server that names no length keeps the conversation to its model.
    expect(chat.modelByTab.bob.contextLimit).toBe(200000)
    info(chat, "bob", { max_context: 200000, context_limit: 50000 })
    expect(chat.modelByTab.bob.contextLimit).toBe(50000)
    // A window nobody knows takes the place of one that was known.
    info(chat, "bob", { context_window: null })
    expect(chat.modelByTab.bob).toMatchObject({ contextWindow: null, maxContext: 200000 })

    info(chat, "alice", {
      ...{ llm_name: "a/first", session_id: "s-42", agent_name: "warm-ember" },
      ...{ config_name: "swe", config_ref: "@kt-biome/creatures/swe" },
    })
    expect(chat.sessionInfo).toMatchObject({
      ...{ llmName: "a/first", sessionId: "s-42", agentName: "warm-ember" },
      ...{ configName: "swe", configRef: "@kt-biome/creatures/swe" },
    })
  })

  it("keeps what it can do until it says otherwise, for root too", () => {
    const chat = openChat({ tabs: ["root", "gamma"], _rootSourceName: "kohaku" })
    info(chat, "gamma", { capabilities: { history_edit: false } })
    info(chat, "kohaku", { capabilities: { history_edit: false } })
    // Older servers leave the field out.
    info(chat, "gamma", { model: "m2" })
    for (const name of ["gamma", "root"]) expect(chat.historyEditSupported(name)).toBe(false)
  })
})

describe("a creature that gets another name", () => {
  it("keeps its messages, draft and place, and a read under the old one changes nothing", async () => {
    const chat = openChat({ tabs: ["alice", "root", "new"], activeTab: "alice" })
    chat.messagesByTab = { alice: [{ id: "m", role: "assistant", content: "Current" }], root: [] }
    chat._rootSourceName = "leader"
    chat.modelByTab.leader = { model: "model" }
    chat.sessionInfo.agentName = "leader"
    chat._ws = { close: vi.fn() }
    const connect = vi.spyOn(chat, "_connectTerrarium").mockImplementation(() => {})
    const load = vi.spyOn(chat, "_loadHistory").mockResolvedValue()
    const reads = []
    vi.spyOn(terrariumAPI, "getHistory").mockImplementation(
      () => new Promise((resolve) => reads.push(resolve)),
    )
    const old = { events: [{ type: "user_message", content: "Obsolete" }] }

    const stale = chat._resyncHistory("alice", { full: true })
    await vi.waitFor(() => expect(reads).toHaveLength(1))
    localStorage.setItem("kt.chat.draft.g1.alice", "draft")
    // What was kept under the name before belongs to somebody who is gone.
    chat.processingByTab.new = true
    chat.branchViewByTab.new = { 9: "obsolete" }
    localStorage.setItem("kt.chat.draft.g1.new", "obsolete draft")
    chat.retarget("alice", "new")
    expect(chat.processingByTab.new).toBeUndefined()
    expect(chat.branchViewByTab.new).toBeUndefined()
    expect(localStorage.getItem("kt.chat.draft.g1.new")).toBe("draft")
    expect(localStorage.getItem("kt.chat.draft.g1.alice")).toBeNull()
    reads[0](old)
    await stale
    expect(chat.messagesByTab.new[0].content).toBe("Current")
    expect(chat.messagesByTab.alice).toBeUndefined()
    expect(chat.activeTab).toBe("new")
    expect(chat.tabs).toEqual(["new", "root"])
    expect(connect).toHaveBeenCalledWith("g1", chat._instanceGeneration, { allTabs: true })

    chat.messagesByTab.chief = [{ content: "obsolete" }]
    const staleRoot = chat._resyncHistory("chief", { full: true })
    await vi.waitFor(() => expect(reads).toHaveLength(2))
    chat.retarget("leader", "chief")
    reads[1](old)
    await staleRoot
    expect(chat._tabForSource("chief")).toBe("root")
    expect(chat.messagesByTab.chief).toBeUndefined()
    expect(chat.tabs).toEqual(["new", "root"])
    expect(chat.sessionInfo.agentName).toBe("chief")
    expect(chat.modelByTab.chief.model).toBe("model")

    // A channel is read again; the line stays, it belongs to the creature.
    connect.mockClear()
    chat.tabs.push("ch:work")
    chat.retarget("ch:work", "ch:team")
    expect(connect).not.toHaveBeenCalled()
    expect(load).toHaveBeenLastCalledWith("ch:team", chat._instanceGeneration)
  })
})

describe("a session that is left", () => {
  it("ends its line and timers, once, and the store can be used again", () => {
    const [close, stop] = [vi.fn(), vi.fn()]
    const chat = openChat({ _ws: { close }, _jobTimer: { stop } })
    const before = chat._instanceGeneration
    for (let twice = 0; twice < 2; twice++) {
      chat.unbindFromInstance()
      expect(close).toHaveBeenCalledOnce()
      expect(stop).toHaveBeenCalledOnce()
    }
    expect(chat._ws).toBeNull()
    expect(chat.wsStatus).toBe("closed")
    expect(chat._instanceGeneration).toBeGreaterThan(before)
    expect(chat._instanceId).toBeNull()
    expect(chat.tabs).toEqual([])
  })

  it("leaves nothing of a saved session on the page of a running one", () => {
    const chat = openChat({
      ...{ _instanceId: "session:saved", _instanceType: "terrarium", tabs: ["root", "swe"] },
      messagesByTab: { root: [{ id: "m1", role: "user", content: "frozen" }] },
      tokenUsage: { root: { prompt: 10, completion: 5, total: 15, cached: 0 } },
      runningJobs: { jobX: { name: "bash", type: "tool", startedAt: 1 } },
      unreadCounts: { swe: 3 },
      queuedMessagesByTab: { root: [{ id: "q1", content: "queued" }] },
      processingByTab: { root: true },
      eventsByTab: { root: [{ type: "text", content: "stale" }] },
      branchViewByTab: { root: { 0: 1 } },
      activeTab: "root",
    })
    Object.assign(chat.sessionInfo, { sessionId: "saved", model: "m", llmName: "p/m" })
    Object.assign(chat.sessionInfo, { agentName: "a", compactThreshold: 999, maxContext: 1000 })
    const before = chat._instanceGeneration

    chat.resetForRouteSwitch()

    expect(chat._instanceGeneration).toBeGreaterThan(before)
    expect([chat._instanceId, chat._instanceType, chat.activeTab]).toEqual([null, null, null])
    expect([chat.tabs, chat.currentMessages]).toEqual([[], []])
    for (const kept of ["messagesByTab", "tokenUsage", "runningJobs", "unreadCounts"])
      expect(chat[kept], kept).toEqual({})
    for (const kept of ["queuedMessagesByTab", "processingByTab", "eventsByTab", "branchViewByTab"])
      expect(chat[kept], kept).toEqual({})
    expect(chat.sessionInfo).toMatchObject({
      ...{ sessionId: "", model: "", llmName: "", agentName: "", configName: "", configRef: "" },
      ...{ compactThreshold: 0, maxContext: 0 },
    })
  })
})
