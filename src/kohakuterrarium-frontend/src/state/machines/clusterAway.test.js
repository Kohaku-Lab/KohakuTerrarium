import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

const feed = vi.hoisted(() => ({ subscriber: null, unwatch: vi.fn() }))
vi.mock("@/platform/ws/serverChanges/feed", () => ({
  watchKind: vi.fn((_kind, subscriber) => {
    feed.subscriber = subscriber
    return feed.unwatch
  }),
}))
vi.mock("@/platform/time/useVisibilityInterval", () => ({
  createVisibilityInterval: (run) => ({
    start: vi.fn(),
    stop: vi.fn(),
    run,
    isRunning: () => true,
  }),
}))
vi.mock("@/platform/api/api", () => ({
  attachAPI: {},
  nodesAPI: { list: vi.fn(), labStatus: vi.fn() },
  sessionAPI: {
    preflightResume: vi.fn(),
    resume: vi.fn(),
    getActive: vi.fn(),
    listOpen: vi.fn(async () => []),
  },
}))

import { nodesAPI, sessionAPI } from "@/platform/api/api"
import { watchKind } from "@/platform/ws/serverChanges/feed"
import { useClusterStore } from "./cluster"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useTabsStore } from "@/state/tabs/tabs"

const nodes = (...rows) => ({ nodes: rows.map(([node_id, status]) => ({ node_id, status })) })
const status = (clients, away = []) => ({
  mode: "lab-host",
  clients: clients.map((node_id) => ({ node_id })),
  away,
})
const DESK = { node_id: "desk", last_seen: 1000, sessions: ["g1"] }

async function lab(clients = ["lab-pc"], away = [DESK]) {
  nodesAPI.list.mockResolvedValue(nodes(...clients.map((id) => [id, "online"])))
  nodesAPI.labStatus.mockResolvedValue(status(clients, away))
  const cluster = useClusterStore()
  await cluster.hydrate()
  return cluster
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
})

describe("cluster store: machines that are not there", () => {
  it("names the machine a session waits for, by the lab's record or by the machine it lives on", async () => {
    const cluster = await lab()
    expect(cluster.awayOf("g1")).toMatchObject({ nodeId: "desk", since: 1_000_000 })
    expect(cluster.awayOf("other")).toBeNull()
    expect(cluster.awayOf("other", "lab-pc")).toBeNull()
    expect(cluster.awayOf("other", "_host")).toBeNull()
    // The lab forgets who was away when the host restarts; the saved row still names the machine.
    expect(cluster.awayOf("old", "attic")).toEqual({ nodeId: "attic", since: null })
  })

  it("names the machines that are too new to join, not those that are connected", async () => {
    nodesAPI.list.mockResolvedValue(nodes(["lab-pc", "online"]))
    const newer = [{ node_id: "desk" }, { node_id: "lab-pc" }]
    nodesAPI.labStatus.mockResolvedValue({ ...status(["lab-pc"]), newer })
    const cluster = useClusterStore()
    await cluster.hydrate()
    expect(cluster.newer).toEqual(["desk"])
  })

  it("waits for no machine with a session whose creatures were removed", async () => {
    const cluster = await lab(
      ["lab-pc"],
      [{ ...DESK, removed: ["g2"], creatures: { cat: "stop" } }],
    )
    expect(cluster.isRemoved("g2")).toBe(true)
    expect(cluster.awayOf("g2", "desk")).toBeNull()
    expect(cluster.isRemoved("g1")).toBe(false)
    expect(cluster.awayOf("g1").creatures).toEqual({ cat: "stop" })
  })

  it("knows the sessions that stop or end as a whole, and tells of it by its key", async () => {
    const cluster = await lab(["lab-pc"], [DESK])
    const before = cluster.awayKey
    expect(cluster.stoppingOf("g1")).toBe("")
    nodesAPI.labStatus.mockResolvedValue(
      status(["lab-pc"], [{ ...DESK, stopping: { g1: "end_session" } }]),
    )
    await cluster.refreshAway()
    expect(cluster.stoppingOf("g1")).toBe("end_session")
    expect(cluster.stoppingOf("g2")).toBe("")
    expect(cluster.awayKey).not.toBe(before)
  })

  it("does not call a team away that goes on without its first machine", async () => {
    const cluster = await lab(["lab-pc"], [{ ...DESK, removed: ["g2"] }])
    expect(cluster.awayOf("g1", "desk")).not.toBeNull()
    const away = [{ ...DESK, removed: ["g2"] }]
    nodesAPI.labStatus.mockResolvedValue({ ...status(["lab-pc"], away), going_on: ["g1", "g2"] })
    const before = cluster.awayKey
    await cluster.refreshAway()
    expect(cluster.awayOf("g1", "desk")).toBeNull()
    expect(cluster.isRemoved("g2")).toBe(false)
    expect(cluster.awayKey).not.toBe(before)
  })

  it("does not call a machine away that is connected again", async () => {
    const cluster = await lab(["desk", "lab-pc"], [DESK])
    expect(cluster.away).toEqual([])
    expect(cluster.awayOf("g1", "desk")).toBeNull()
  })

  it("keeps a session with its machine that is back until it runs there again", async () => {
    const cluster = await lab(["lab-pc"], [DESK])
    const before = cluster.awayKey
    nodesAPI.labStatus.mockResolvedValue({
      ...status(["desk", "lab-pc"], []),
      returning: [{ node_id: "desk", sessions: ["g1"] }],
    })
    await cluster.refreshAway()
    expect(cluster.awayOf("g1", "desk")).toMatchObject({ nodeId: "desk", returning: true })
    expect(cluster.away).toEqual([])
    expect(cluster.awayKey).not.toBe(before)
    nodesAPI.labStatus.mockResolvedValue(status(["desk", "lab-pc"], []))
    await cluster.refreshAway()
    expect(cluster.awayOf("g1", "desk")).toBeNull()
  })

  it("says that a machine is back only once its sessions are known to run", async () => {
    const cluster = await lab(["lab-pc"], [DESK])
    const conversations = useConversationsStore()
    const row = { id: "g1", saved_name: "g1", runtime_id: "g1", node_id: "desk" }
    conversations.rows = [{ ...row, is_live: false }]
    const isShown = () => conversations.rows.some((one) => one.is_live) || !!cluster.awayOf("g1")
    let answer
    sessionAPI.listOpen.mockReturnValueOnce(new Promise((done) => (answer = done)))
    nodesAPI.labStatus.mockResolvedValue(status(["desk", "lab-pc"], []))
    const asked = cluster.refreshAway()
    await vi.waitFor(() => expect(sessionAPI.listOpen).toHaveBeenCalled())
    expect(isShown()).toBe(true)
    answer([{ ...row, is_live: true }])
    await asked
    expect([isShown(), cluster.awayOf("g1")]).toEqual([true, null])
  })

  it("asks again when the running sessions change, and tells by its key", async () => {
    const cluster = await lab(["desk"], [])
    const before = cluster.awayKey
    cluster.startPolling()
    nodesAPI.labStatus.mockResolvedValue(status([], [DESK]))
    await feed.subscriber.changed()
    expect(cluster.awayOf("g1").nodeId).toBe("desk")
    expect(cluster.awayKey).not.toBe(before)
    cluster.stopPolling()
    expect(feed.unwatch).toHaveBeenCalled()
  })

  it("reads the inventory again when a machine left and came back between two looks", async () => {
    const cluster = await lab([], [])
    cluster.startPolling()
    expect(cluster.workerSites).toEqual([])
    nodesAPI.list.mockResolvedValue(nodes(["lab-pc", "online"]))
    nodesAPI.labStatus.mockResolvedValue(status(["lab-pc"]))
    const { changed } = watchKind.mock.calls.find(([kind]) => kind === "active_sessions")[1]
    await changed()
    await vi.waitFor(() => expect(cluster.workerSites.map((s) => s.nodeId)).toEqual(["lab-pc"]))
    const asked = nodesAPI.list.mock.calls.length
    await changed()
    expect(nodesAPI.list).toHaveBeenCalledTimes(asked)
    cluster.stopPolling()
  })

  it("keeps the last answer when the lab does not answer, and drops an answer that a newer one passed", async () => {
    const cluster = await lab()
    nodesAPI.labStatus.mockRejectedValueOnce(new Error("no answer"))
    await cluster.refreshAway()
    expect(cluster.away).toHaveLength(1)

    let late
    nodesAPI.labStatus.mockReturnValueOnce(new Promise((done) => (late = done)))
    const slow = cluster.refreshAway()
    nodesAPI.labStatus.mockResolvedValueOnce(status(["desk"]))
    await cluster.refreshAway()
    late(status([], [DESK]))
    await slow
    expect(cluster.away).toEqual([])
  })

  it("knows the machines that are connected and silent, and forgets everything without a lab", async () => {
    const cluster = await lab(["desk", "lab-pc"], [])
    cluster.setSilent(["desk"])
    expect(cluster.isSilent("desk")).toBe(true)
    await cluster.hydrate()
    expect(cluster.isSilent("desk")).toBe(false)
    nodesAPI.list.mockResolvedValue(nodes(["desk", "unreachable"]))
    await cluster.hydrate()
    expect(cluster.isSilent("desk")).toBe(true)

    nodesAPI.list.mockRejectedValue({ response: { status: 404 } })
    await cluster.hydrate()
    expect(cluster.isSilent("desk")).toBe(false)
    expect(cluster.awayOf("g1", "attic")).toBeNull()
  })
})

describe("opening a session whose machine is away", () => {
  it("opens its tab and resumes nothing, from a saved row or an open conversation", async () => {
    await lab()
    const tabs = useTabsStore()
    const id = await tabs.createSession({ kind: "resume", sessionName: "g1", onNode: "desk" })
    expect(id).toBeNull()
    expect(tabs.activeTab).toMatchObject({ kind: "attach", target: "g1" })

    tabs.closeTab("attach:g1")
    const row = {
      id: "c1",
      saved_name: "g1",
      node_id: "desk",
      is_live: false,
      config_name: "Notes",
    }
    expect(await useConversationsStore().openSurface(row, "chat")).toBe("g1")
    expect(tabs.activeTab).toMatchObject({ target: "g1", config_name: "Notes" })
    expect(sessionAPI.preflightResume).not.toHaveBeenCalled()
    expect(sessionAPI.resume).not.toHaveBeenCalled()
  })

  it("resumes at once on another machine, and on its own once that is back", async () => {
    await lab()
    sessionAPI.preflightResume.mockResolvedValue({ ready: true })
    sessionAPI.resume.mockResolvedValue({ instance_id: "g1", session_name: "Notes" })
    sessionAPI.getActive.mockRejectedValue(new Error("not needed"))
    const tabs = useTabsStore()
    const resume = (onNode) => tabs.createSession({ kind: "resume", sessionName: "g1", onNode })
    expect(await resume("lab-pc")).toBe("g1")
    nodesAPI.labStatus.mockResolvedValue(status(["desk", "lab-pc"]))
    expect(await resume("desk")).toBe("g1")
    expect(sessionAPI.resume.mock.calls.map(([, opts]) => opts.onNode)).toEqual(["lab-pc", "desk"])
  })
})
