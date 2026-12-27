import { createPinia, setActivePinia } from "pinia"
import { nextTick } from "vue"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { useChatStore } from "@/features/chat/store/chat"
import { useClusterStore } from "@/state/machines/cluster"
import { useNodeProcessStore } from "@/state/machines/nodeProcess"
import { useAuthStore } from "@/platform/hosts/auth"
import { useNotificationsStore } from "@/state/attention/notifications"
import { workForScope } from "@/state/attention/attention"

vi.mock("@/platform/api/api", async (original) => {
  const actual = await original()
  const input = {
    sendInput: vi.fn(),
    waitingInput: vi.fn(),
    sendAnswers: vi.fn(async () => Promise.reject(new Error("no connection"))),
    withdrawInput: vi.fn(),
    withdrawAnswer: vi.fn(),
  }
  return { ...actual, terrariumAPI: { ...actual.terrariumAPI, ...input } }
})
import { terrariumAPI } from "@/platform/api/api"
import { serverSilent } from "@/platform/ws/serverSilent"

const LOST = { code: 1012, reason: "node lost" }

let sockets
let chat
let cluster
let opens

/** Open a socket the way a session does, reconnecting to the same place. */
function connect() {
  chat._openWs({
    generation: chat._instanceGeneration,
    path: "/ws/chat",
    onOpen: () => (opens += 1),
    reconnect: connect,
  })
}

const last = () => sockets.at(-1)

/** The server takes the connection and ends it at once. */
function refuse(event = LOST) {
  last().onopen()
  last().onclose(event)
}

/** Wait until the next attempt, and say how long that took. */
function untilNext() {
  const before = sockets.length
  for (let waited = 100; waited <= 20_000; waited += 100) {
    vi.advanceTimersByTime(100)
    if (sockets.length > before) return waited
  }
  return null
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.useFakeTimers()
  sockets = []
  opens = 0
  vi.stubGlobal(
    "WebSocket",
    class {
      static OPEN = 1
      get readyState() {
        return chat.wsStatus === "open" ? 1 : 3
      }
      constructor() {
        this.close = vi.fn()
        this.send = vi.fn()
        sockets.push(this)
      }
    },
  )
  chat = useChatStore()
  cluster = useClusterStore()
  cluster.markSiteOffline = vi.fn()
  cluster.$patch({ mode: "lab-host", connected: ["desk"], away: [], silent: [] })
  chat._instanceId = chat._instanceGraphId = "graph_1"
  chat.sessionInfo = { ...chat.sessionInfo, homeNode: "desk" }
})

afterEach(() => {
  chat._cleanup()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const toasts = () => useNotificationsStore().history.length

describe("chat of a session whose machine leaves", () => {
  it("waits longer each time and tells it once", () => {
    connect()
    const waits = []
    for (let i = 0; i < 7; i++) {
      refuse()
      waits.push(untilNext())
    }
    expect(waits).toEqual([500, 1000, 2000, 4000, 8000, 10_000, 10_000])
    expect(toasts()).toBe(1)
  })

  it("is back at once with the login it was refused for", async () => {
    connect()
    for (let i = 0; i < 6; i++) {
      refuse()
      untilNext()
    }
    useAuthStore().statusByHost = { _same_origin: "login" }
    refuse()
    await nextTick()
    const before = sockets.length
    useAuthStore().statusByHost = { _same_origin: "ok" }
    await nextTick()
    expect(sockets.length).toBe(before + 1)
  })

  it("starts over after a frame or a connection that lasted", () => {
    connect()
    refuse()
    untilNext()
    refuse()
    untilNext()
    last().onopen()
    last().onmessage({ data: JSON.stringify({ type: "error", content: "no creature" }) })
    last().onclose(LOST)
    expect(untilNext()).toBe(2000)

    last().onopen()
    last().onmessage({ data: JSON.stringify({ type: "idle", source: "" }) })
    last().onclose(LOST)
    expect(untilNext()).toBe(500)
    expect(toasts()).toBe(2)

    refuse()
    untilNext()
    last().onopen()
    vi.advanceTimersByTime(5000)
    last().onclose(LOST)
    expect(untilNext()).toBe(500)
  })

  it.each([
    ["away", { connected: [], away: [{ nodeId: "desk", since: 1, sessions: ["graph_1"] }] }],
    ["silent", { silent: ["desk"] }],
  ])(
    "says nothing about a machine the page shows as %s, and is back with it",
    async (_n, state) => {
      cluster.$patch(state)
      connect()
      for (let i = 0; i < 5; i++) {
        refuse()
        untilNext()
      }
      refuse()
      expect(toasts()).toBe(0)

      const before = sockets.length
      cluster.$patch({ connected: ["desk"], away: [], silent: [] })
      await nextTick()
      expect(sockets).toHaveLength(before + 1)
      last().onopen()
      vi.advanceTimersByTime(20_000)
      expect(sockets).toHaveLength(before + 1)
      expect(opens).toBe(7)
    },
  )

  it("is back at once when the process of this computer's creatures is", async () => {
    const node = useNodeProcessStore()
    const says = (state) => {
      node.status = { separate: true, state }
      return nextTick()
    }
    chat.sessionInfo = { ...chat.sessionInfo, homeNode: "_host" }
    connect()
    await says("restarting")
    for (let i = 0; i < 5; i++) {
      refuse()
      untilNext()
    }
    refuse()
    const before = sockets.length
    await says("stopped")
    await says("starting")
    expect(sockets).toHaveLength(before)
    await says("ready")
    expect(sockets).toHaveLength(before + 1)
  })

  it("does not blame the machine for another end of the connection", () => {
    connect()
    refuse({ code: 1000, reason: "" })
    refuse({ code: 1006, reason: "" })
    expect(toasts()).toBe(0)
    expect(cluster.markSiteOffline).not.toHaveBeenCalled()
  })

  it("comes back at once when the team changed, and knows again who works", async () => {
    chat.tabs = ["alice"]
    chat.activeTab = "alice"
    chat.messagesByTab = { alice: [], bob: [], ren: [] }
    chat._connectTerrarium("graph_1", chat._instanceGeneration)
    last().onopen()
    chat.processingByTab = { alice: false, bob: true, ren: true }
    chat.runningJobs = { j1: { tab: "ren" }, j2: { tab: "bob" } }
    // Ren left with their machine; bob is still at work.
    chat._loadHistory = vi.fn(async (tab) => tab !== "ren")
    last().onclose({ code: 1012, reason: "team changed" })
    await vi.advanceTimersByTimeAsync(0)
    expect(sockets).toHaveLength(2)
    expect(toasts()).toBe(0)
    last().onopen()
    await vi.advanceTimersByTimeAsync(0)
    expect(chat._loadHistory.mock.calls.map(([tab]) => tab).sort()).toEqual(["alice", "bob", "ren"])
    expect(chat.processingByTab).toEqual({ alice: false, bob: true })
    expect(Object.keys(chat.runningJobs)).toEqual(["j2"])
  })

  it("takes a new socket when the server answers after a silence, whatever became of the old one", async () => {
    connect()
    const old = last()
    old.onopen()
    serverSilent.value = true
    await nextTick()
    expect(sockets).toHaveLength(1)
    serverSilent.value = false
    await nextTick()
    expect(untilNext()).toBeLessThanOrEqual(1000)
    last().onopen()
    // The old one says only now that it is gone.
    old.onclose({ code: 1006, reason: "" })
    expect(untilNext()).toBe(null)
    expect(chat.wsStatus).toBe("open")
  })

  it("reconnects no more once the session is left", async () => {
    cluster.$patch({ connected: [], silent: ["desk"] })
    connect()
    refuse()
    const before = sockets.length
    chat._cleanup()
    cluster.$patch({ connected: ["desk"], silent: [] })
    await nextTick()
    vi.advanceTimersByTime(20_000)
    expect(sockets).toHaveLength(before)
  })
})

describe("a session while its machine is away", () => {
  const AWAY = { connected: [], away: [{ nodeId: "desk", since: 1, sessions: ["graph_1"] }] }
  const HERE = { connected: ["desk"], away: [], silent: [] }
  const TYPED = 1_760_000_000
  const flush = () => vi.advanceTimersByTimeAsync(0)
  const queue = () => chat.queuedMessagesByTab.alice || []
  const texts = () => chat.messagesByTab.alice.map((m) => m.content)
  const frame = (data) =>
    last().onmessage({ data: JSON.stringify({ source: "alice", ts: 1, ...data }) })
  let held

  beforeEach(() => {
    held = []
    terrariumAPI.sendInput.mockReset().mockImplementation(async (_sid, _name, input) => {
      const { event_id, content } = input
      const waiting = { event_id, content, machine: "desk", typed_at: TYPED + held.length }
      held.push(waiting)
      return { waiting }
    })
    terrariumAPI.waitingInput.mockReset().mockImplementation(async () => ({ inputs: [...held] }))
    terrariumAPI.withdrawAnswer.mockReset().mockResolvedValue({ withdrawn: true })
    terrariumAPI.withdrawInput.mockReset().mockResolvedValue({ withdrawn: true })
    chat.tabs = ["alice"]
    chat.activeTab = "alice"
    chat.messagesByTab = { alice: [] }
    chat._historyLoaded = true
    chat._resyncHistory = vi.fn().mockResolvedValue(true)
  })

  /** The creature works on a call, then its machine leaves. */
  async function leave() {
    connect()
    last().onopen()
    chat._historyLoaded = true
    frame({ type: "processing_start" })
    frame({ type: "text", content: "Let me see" })
    frame({ type: "activity", activity_type: "tool_start", name: "bash", job_id: "j1", id: "j1" })
    expect(chat.processingByTab.alice).toBe(true)
    expect(Object.keys(chat.runningJobs)).toEqual(["j1"])
    expect(chat._jobTimer).not.toBeNull()
    expect(chat.awayMachine).toBe("")
    expect(workForScope("default").busy).toBe(true)
    last().onclose(LOST)
    cluster.$patch(AWAY)
    await flush()
  }

  it("shows nothing as running, and does so again once the machine is back", async () => {
    await leave()
    expect(chat.awayMachine).toBe("desk")
    expect(chat.processingByTab.alice).toBeFalsy()
    expect(chat.runningJobs).toEqual({})
    expect(chat._jobTimer).toBeNull()
    expect(chat.messagesByTab.alice.at(-1)._streaming).toBe(false)
    expect(workForScope("default")).toMatchObject({ busy: false, completed: 0 })

    // The saved history knows the call as open; it does not run here.
    chat._restoreRunningState("alice", { j1: { name: "bash", startedAt: 1 } })
    expect(chat.runningJobs).toEqual({})
    // So does an answer that was under way when the machine left.
    chat.processingByTab.alice = true
    chat._publishWorkSnapshot("alice", true)
    expect(chat.processingByTab.alice).toBe(false)
    expect(workForScope("default").busy).toBe(false)

    // A connection that the server ends at once is no sign of the machine.
    refuse()
    await flush()
    expect(chat.awayMachine).toBe("desk")

    cluster.$patch(HERE)
    await flush()
    last().onopen()
    chat._historyLoaded = true
    frame({ type: "processing_start" })
    expect(chat.processingByTab.alice).toBe(true)
  })

  it("keeps what is typed until the machine is back, then shows it as a turn", async () => {
    await leave()
    await chat.send("Go on with this", { tab: "alice" })
    const [sid, name, input] = terrariumAPI.sendInput.mock.calls[0]
    expect([sid, name]).toEqual(["graph_1", "alice"])
    expect(input.content).toEqual([{ type: "text", text: "Go on with this" }])
    const waits = { waitsFor: "desk", waitsSince: TYPED * 1000 }
    expect(queue()).toMatchObject([{ eventId: input.event_id, ...waits }])
    expect(chat.processingByTab.alice).toBeFalsy()

    cluster.$patch(HERE)
    await flush()
    last().onopen()
    chat._historyLoaded = true
    held = []
    frame({ type: "user_input", content: "Go on with this", pending_id: input.event_id })
    expect(queue()).toEqual([])
    expect(texts().at(-1)).toBe("Go on with this")
  })

  it("gives a message the answer before it to carry, until that is taken back", async () => {
    chat._instanceGraphId = "graph_1"
    connect()
    last().onopen()
    const asked = { role: "ui_event", eventId: "ev_1", interactive: true, viaWidget: true }
    chat.messagesByTab.alice = [{ id: "w1", ...asked, payload: { prompt: "Which colour?" } }]
    chat.submitUIReply("alice", "ev_1", "submit", { text: "Green" })
    const [sent] = last()
      .send.mock.calls.map(([one]) => JSON.parse(one))
      .slice(-1)
    last().onclose(LOST)
    cluster.$patch(AWAY)
    await flush()

    await chat.send("and a boat", { tab: "alice" })
    const [, , input] = terrariumAPI.sendInput.mock.calls.at(-1)
    // Under the id it went out with, so that the machine takes it once.
    expect(input.answers).toMatchObject([
      { type: "widget_msg", event_id: "ev_1", data: { text: "Green" }, confirm: sent.confirm },
    ])
    expect(sent.confirm).toBeTruthy()

    terrariumAPI.withdrawAnswer.mockRejectedValueOnce(new Error("no connection"))
    await chat.takeAnswerBack("ev_1")
    expect(Object.keys(chat.answersOut)).toEqual(["ev_1"])
    await chat.takeAnswerBack("ev_1")
    expect(terrariumAPI.withdrawAnswer).toHaveBeenLastCalledWith("graph_1", "alice", "ev_1")
    expect(chat.answersOut).toEqual({})
    await chat.send("more", { tab: "alice" })
    expect(terrariumAPI.sendInput.mock.calls.at(-1)[2].answers).toBeUndefined()
  })

  describe("a question of a creature whose machine is away", () => {
    const asked = { role: "ui_event", eventId: "ev_1", interactive: true, uiEventType: "ask_text" }
    const question = (ends = {}) => ({
      id: "w1",
      ...asked,
      payload: { prompt: "Which colour?" },
      ...ends,
    })
    const GREEN = { repliedActionId: "submit", repliedValues: { text: "Green" } }
    const shown = () => chat.messagesByTab.alice.find((one) => one.eventId === "ev_1")
    let answers
    const serverHolds = () => {
      answers = []
      terrariumAPI.waitingInput.mockImplementation(async () => ({ inputs: [], answers }))
      terrariumAPI.sendAnswers.mockImplementation(async (_id, _tab, [frame]) => {
        const { event_id, action_id, values } = frame
        answers = [{ event_id, action_id, values, machine: "desk" }]
        return { waiting: answers }
      })
      terrariumAPI.withdrawAnswer.mockImplementation(async () => (answers = []))
    }
    const historyHas = (message) =>
      vi.spyOn(chat, "_resyncHistory").mockImplementation(async () => {
        // Read again, it is laid over the row on the screen.
        chat._setMessages("alice", [message])
        return true
      })
    beforeEach(async () => {
      chat._instanceGraphId = "graph_1"
      chat.tabs = ["alice"]
      serverHolds()
      connect()
      last().onopen()
      last().onclose(LOST)
      cluster.$patch(AWAY)
      await flush()
      chat.messagesByTab.alice = [question()]
      chat._historyLoaded = true
    })
    const answer = async () => {
      expect(chat.submitUIReply("alice", "ev_1", "submit", { text: "Green" })).toBe(true)
      await flush()
    }

    it.each([
      ["got it", question({ replied: true, ...GREEN }), {}],
      ["had another", question({ replied: true, repliedActionId: "no" }), { ended: true }],
      ["did not get it, as another device took it back", question(), null],
    ])("is answered at once, and its creature %s", async (_, later, out) => {
      await answer()
      expect(shown()).toMatchObject({ ...GREEN, answerWaits: true, answerWaitsFor: "desk" })
      expect(chat.answersOut.ev_1.machine).toBe("desk")
      // A message said after it does not carry it a second time.
      expect(chat._answersBefore("alice")).toEqual([])

      cluster.$patch(HERE)
      answers = []
      historyHas(later)
      await chat._reviewWaiting()
      const sent = last().send.mock.calls.map(([one]) => JSON.parse(one).type)
      expect(sent).not.toContain("ui_reply")
      if (out?.ended) expect(chat.answersOut.ev_1).toMatchObject(out)
      else expect(chat.answersOut).toEqual({})
      expect(!!shown().replied).toBe(!!out)
      expect(!!shown().answerWaits).toBe(false)
    })

    it("is open again when the answer is taken back", async () => {
      await answer()
      await chat.takeAnswerBack("ev_1")
      expect(answers).toEqual([])
      expect([shown().replied, chat.answersOut]).toEqual([false, {}])
    })

    it("shows the answer that another device gave", async () => {
      answers = [{ event_id: "ev_1", action_id: "submit", values: { text: "Green" } }]
      await chat._reviewWaiting()
      expect(shown()).toMatchObject({ replied: true, ...GREEN, answerWaits: true })
    })

    // Fault: who listens hears that it waits for a connection, and never of the machine.
    it("is told to a screen reader once it is known what the answer waits for", async () => {
      const heard = []
      const listen = async (ms) => {
        for (let gone = 0; gone < ms; gone += 50) {
          await vi.advanceTimersByTimeAsync(50)
          const now = document.querySelector("[data-test=said-status]")?.textContent
          if (now && now !== heard.at(-1)) heard.push(now)
        }
      }
      const hand = terrariumAPI.sendAnswers.getMockImplementation()
      const fails = async () => Promise.reject(new Error("no connection"))
      for (const takes of [fails, hand])
        terrariumAPI.sendAnswers.mockImplementationOnce(async (...args) => {
          await new Promise((done) => setTimeout(done, 1500))
          return takes(...args)
        })
      await answer()
      await listen(1400)
      expect(heard).toEqual([])
      await listen(30_000)
      const waits = ["sent when connected", "waits for desk"]
      expect(heard).toEqual(waits.map((what) => `Green · Which colour? · ${what}`))
    })

    it("hands an answer over later that the server did not take", async () => {
      terrariumAPI.sendAnswers.mockRejectedValueOnce(new Error("no connection"))
      await answer()
      expect([shown().answerWaits, chat.answersOut.ev_1.machine]).toEqual([true, ""])
      await vi.advanceTimersByTimeAsync(10_000)
      await flush()
      expect(chat.answersOut.ev_1.machine).toBe("desk")
    })
  })

  it("shows a message once that was sent again after its answer was lost", async () => {
    await leave()
    const take = terrariumAPI.sendInput.getMockImplementation()
    terrariumAPI.sendInput.mockImplementationOnce(async (...args) => {
      await take(...args)
      throw Object.assign(new Error("timeout"), { code: "ECONNABORTED" })
    })
    await expect(chat.send("Go on", { tab: "alice" })).rejects.toThrow("timeout")
    await chat.send("Go on", { tab: "alice" })
    const ids = terrariumAPI.sendInput.mock.calls.map(([, , input]) => input.event_id)
    expect(new Set(ids).size).toBe(1)
    expect(queue().map((row) => row.eventId)).toEqual([ids[0]])
    await chat.send("Go on", { tab: "alice" })
    expect(queue()).toHaveLength(2)
  })

  it("keeps what is typed for one creature that is away while the session goes on", async () => {
    chat.sessionInfo = { ...chat.sessionInfo, homeNode: "_host" }
    const session = (status) => ({ creatures: [{ name: "alice", status, home_node: "desk" }] })
    connect()
    last().onopen()
    chat.processingByTab = { alice: true, bob: true }
    chat.runningJobs = { j1: { tab: "alice" }, j2: { tab: "bob" } }
    chat._noteAway(session("away"))
    expect(chat.machineAwayAt("alice")).toBe("desk")
    expect(chat.machineAwayAt("bob")).toBe("")
    expect(chat.processingByTab.alice).toBeFalsy()
    expect(chat.processingByTab.bob).toBe(true)
    expect(Object.keys(chat.runningJobs)).toEqual(["j2"])

    last().send.mockClear()
    await chat.send("Later", { tab: "alice" })
    expect(last().send).not.toHaveBeenCalled()
    expect(queue()).toMatchObject([{ waitsFor: "desk" }])

    // The machine is there again, but the creature did not come back on it.
    const missed = { name: "alice", status: "away", home_node: "desk", notBack: { error: "no" } }
    chat._noteAway({ creatures: [missed] })
    await flush()
    expect(chat.machineAwayAt("alice")).toBe("alice")
    expect(queue()).toMatchObject([{ waitsFor: "alice" }])

    // It is back and has the message, which its history shows.
    const [sent] = queue()
    held = []
    chat._resyncHistory = vi.fn(async () => {
      chat.messagesByTab.alice = [{ id: "u", role: "user", eventId: sent.eventId, content: "x" }]
      return true
    })
    chat._noteAway(session("running"))
    await flush()
    expect(queue()).toEqual([])
  })

  it("reaches a creature on a machine that came after the connection without it", async () => {
    chat.sessionInfo = { ...chat.sessionInfo, homeNode: "_host" }
    const at = (name, home_node, status = "idle") => ({ name, home_node, status })
    const session = (status) => ({ creatures: [at("lead", "_host"), at("alice", "desk", status)] })
    connect()
    chat._noteAway(session("away"))
    last().onopen()
    chat._historyLoaded = true
    const first = last()
    chat._noteAway(session("idle"))

    // Its machine is there, but this connection does not reach it.
    terrariumAPI.sendInput.mockResolvedValue({ waiting: null })
    first.send.mockClear()
    await chat.send("Hello", { tab: "alice" })
    expect(first.send).not.toHaveBeenCalled()
    expect(terrariumAPI.sendInput).toHaveBeenCalledTimes(1)
    expect(texts()).toEqual(["Hello"])
    const asked = { role: "ui_event", interactive: true, uiEventType: "ask_text" }
    const question = { id: "w1", eventId: "ev_1", ...asked, payload: { prompt: "Which colour?" } }
    chat.messagesByTab.alice.push(question)
    terrariumAPI.sendAnswers.mockReset().mockRejectedValueOnce(new Error("no connection"))
    terrariumAPI.sendAnswers.mockResolvedValue({ waiting: [] })
    expect(chat.submitUIReply("alice", "ev_1", "submit", { text: "Green" })).toBe(true)
    await vi.advanceTimersByTimeAsync(10_000)
    expect(terrariumAPI.sendAnswers).toHaveBeenCalledTimes(2)
    expect(chat.answersOut).toEqual({})
    const shown = chat.messagesByTab.alice.find((one) => one.eventId === "ev_1")
    expect(shown).toMatchObject({ replied: true, answerWaits: false })
    expect(first.send).not.toHaveBeenCalled()

    // The server ends it, and the next one has the machine.
    first.onclose({ code: 1012, reason: "team changed" })
    await flush()
    expect(last()).not.toBe(first)
    last().onopen()
    chat._historyLoaded = true
    const second = last()
    await chat.send("Again", { tab: "alice" })
    expect(second.send).toHaveBeenCalled()
  })

  it("reads the conversation of a creature that is back again, without being asked", async () => {
    connect()
    last().onopen()
    chat._historyLoaded = true
    chat.tabs = ["alice", "bob"]
    chat.activeTab = "bob"
    const session = (status) => ({
      creatures: [
        { name: "alice", status: "idle", home_node: "_host" },
        { name: "bob", status, home_node: "desk" },
      ],
    })
    chat._noteAway(session("away"))
    chat.historyPageByTab = { bob: { initialized: false, loadFailed: true, loadError: "no" } }
    const read = (chat._resyncHistory = vi.fn(async () => true))
    chat._noteAway(session("away"))
    expect(read).not.toHaveBeenCalled()
    // Alice works, so the connection stays the one it is.
    chat.processingByTab = { alice: true }
    chat._noteAway(session("idle"))
    await flush()
    expect(read.mock.calls.map(([tab]) => tab)).toEqual(["bob"])
    expect(chat.historyPageByTab.bob.loadFailed).toBe(false)

    // One that ended when its machine came back has nothing to read.
    chat._noteAway(session("away"))
    read.mockClear()
    expect(chat.historyEditSupported("bob")).toBe(true)
    chat._noteAway({ creatures: session("idle").creatures.slice(0, 1) })
    await flush()
    expect(read).not.toHaveBeenCalled()
    // Nor can anything in its conversation be run again, until it is in the session again.
    expect(["alice", "bob"].map(chat.historyEditSupported)).toEqual([true, false])
    chat._noteAway(session("idle"))
    expect(chat.historyEditSupported("bob")).toBe(true)
  })

  it("becomes an ordinary queued message when the creature is still at work", async () => {
    await leave()
    await chat.send("And this", { tab: "alice" })
    const { event_id: id } = terrariumAPI.sendInput.mock.calls[0][2]
    cluster.$patch(HERE)
    await flush()
    last().onopen()
    chat._historyLoaded = true
    frame({ type: "processing_start" })
    expect(queue()).toMatchObject([{ waitsFor: "desk" }])
    frame({ type: "user_input", content: "And this", pending_id: id })
    expect(queue()).toHaveLength(1)
    expect(queue()[0].waitsFor).toBeUndefined()
    expect(texts()).not.toContain("And this")
  })

  it("drops a message that arrived before the page was back, and names one that was lost", async () => {
    await leave()
    await chat.send("arrived", { tab: "alice" })
    await chat.send("lost", { tab: "alice" })
    const [first] = queue()
    held = []
    chat._resyncHistory = vi.fn(async () => {
      chat.messagesByTab.alice = [{ id: "u", role: "user", eventId: first.eventId, content: "x" }]
      return true
    })
    cluster.$patch(HERE)
    await flush()
    last().onopen()
    frame({ type: "idle" })
    chat._flushWsBuffer(chat._instanceGeneration)
    await flush()
    expect(queue()).toMatchObject([{ content: "lost", undelivered: true }])
    expect(await chat.cancelQueuedMessage("alice", queue()[0].eventId)).toBe(true)
    expect(terrariumAPI.withdrawInput).not.toHaveBeenCalled()
    expect(queue()).toEqual([])
  })

  it("waits without a limit, and asks for nothing while the machine is away", async () => {
    await leave()
    await chat.send("no hurry", { tab: "alice" })
    terrariumAPI.waitingInput.mockClear()
    await vi.advanceTimersByTimeAsync(48 * 3_600_000)
    expect(queue()).toMatchObject([{ content: "no hurry", waitsFor: "desk" }])
    expect(queue()[0].undelivered).toBeUndefined()
    expect(terrariumAPI.waitingInput).not.toHaveBeenCalled()
  })

  it("names a message that the machine refuses after it is back", async () => {
    await leave()
    await chat.send("refused", { tab: "alice" })
    cluster.$patch(HERE)
    await flush()
    last().onopen()
    frame({ type: "idle" })
    chat._flushWsBuffer(chat._instanceGeneration)
    await flush()
    expect(queue()[0].undelivered).toBeUndefined()
    held = []
    await vi.advanceTimersByTimeAsync(10_000)
    expect(queue()).toMatchObject([{ content: "refused", undelivered: true }])
  })

  it("shows what waited before the page was loaded, once", async () => {
    held = [
      { event_id: "c_1", content: "typed before", machine: "desk", typed_at: TYPED },
      {
        event_id: "c_2",
        content: [{ type: "text", text: "in parts" }],
        machine: "desk",
        typed_at: TYPED + 60,
      },
    ]
    await leave()
    const since = TYPED * 1000
    expect(queue()).toMatchObject([
      { eventId: "c_1", content: "typed before", waitsFor: "desk", waitsSince: since },
      { eventId: "c_2", content: "in parts", waitsFor: "desk", waitsSince: since + 60_000 },
    ])
    await chat._reviewWaiting()
    expect(queue()).toHaveLength(2)
    expect(await chat.cancelQueuedMessage("alice", "c_1")).toBe(true)
    expect(queue()).toMatchObject([{ eventId: "c_2" }])
  })

  it("takes a waiting message back unless it is on its way", async () => {
    await leave()
    await chat.send("never mind", { tab: "alice" })
    const { eventId } = queue()[0]
    terrariumAPI.withdrawInput.mockResolvedValueOnce({ withdrawn: false })
    expect(await chat.cancelQueuedMessage("alice", eventId)).toBe(false)
    expect(queue()).toMatchObject([{ cancelling: false }])
    expect(await chat.cancelQueuedMessage("alice", eventId)).toBe(true)
    expect(terrariumAPI.withdrawInput).toHaveBeenLastCalledWith("graph_1", "alice", eventId)
    expect(queue()).toEqual([])
  })

  it("keeps a message here, not at the machine, when only the connection is gone", async () => {
    connect()
    last().onopen()
    last().onclose({ code: 1006, reason: "" })
    await chat.send("hello", { tab: "alice" })
    expect(queue()).toMatchObject([{ content: "hello", awaitsLink: true }])
    expect(terrariumAPI.sendInput).not.toHaveBeenCalled()
  })
})
