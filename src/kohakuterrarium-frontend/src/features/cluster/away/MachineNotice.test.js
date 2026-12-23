import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", () => ({
  attachAPI: {},
  nodesAPI: { labStatus: vi.fn() },
  sessionAPI: { keepActive: vi.fn() },
  terrariumAPI: { waitingInputs: vi.fn(), withdrawInput: vi.fn() },
}))
vi.mock("element-plus", () => ({ ElMessage: { error: vi.fn() } }))
vi.mock("@/features/canvas/store/pearlsApi", () => ({ pearlsAPI: { saved: vi.fn() } }))
vi.mock("@/features/chat/widgets/app/AppFrame.vue", () => ({
  __esModule: true,
  default: { props: ["html"], template: "<div data-test='frame'>{{ html }}</div>" },
}))

import { ElMessage } from "element-plus"

import MachineNotice from "./MachineNotice.vue"
import { momentLabel } from "./useMachineTexts"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"
import { useWantedPearl } from "@/features/canvas/store/wantedPearl"
import { useSessionDetailStore } from "@/features/history/store/sessionDetail"
import { useClusterStore } from "@/features/cluster/store/cluster"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useInstancesStore } from "@/features/shell/store/instances"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { sessionAPI, terrariumAPI } from "@/platform/api/api"

const DESK = { nodeId: "desk", since: Date.now(), sessions: ["g1"] }
const at = (w, name) => w.find(`[data-test='machine-${name}']`)
let createSession

function notice(connected, props = {}) {
  const cluster = useClusterStore()
  cluster.connected = connected
  vi.spyOn(cluster, "refreshAway").mockResolvedValue()
  return mount(MachineNotice, { props: { machine: DESK, sessionName: "g1", ...props } })
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  createSession = vi.spyOn(useTabsStore(), "createSession").mockResolvedValue("g1")
  vi.spyOn(useInstancesStore(), "fetchAll").mockResolvedValue(true)
  vi.spyOn(useConversationsStore(), "fetchAll").mockResolvedValue(true)
})

describe("MachineNotice", () => {
  it("names the machine and since when, and resumes on the other one with one click", async () => {
    const w = notice(["lab-pc"])
    expect(at(w, "sentence").text()).toBe(`desk is away since ${momentLabel(DESK.since, "en")}.`)
    expect(at(w, "on-return").text()).toBe(
      "When desk returns, its copy stops; what it did alone is kept as a separate session.",
    )
    expect(at(w, "target").exists()).toBe(false)
    await at(w, "resume").trigger("click")
    await flushPromises()
    expect(createSession).toHaveBeenCalledWith(
      expect.objectContaining({ kind: "resume", sessionName: "g1", onNode: "lab-pc" }),
    )
    expect(useClusterStore().refreshAway).toHaveBeenCalled()
  })

  it.each([
    ["stop_session", "This session stops once desk is back."],
    ["end_session", "This session ends once desk is back."],
  ])("says that the session is to %s, and takes it back", async (action, said) => {
    const cluster = useClusterStore()
    cluster.away = [{ ...DESK, stopping: { g1: action } }]
    const w = notice([])
    cluster.refreshAway.mockImplementation(async () => {
      cluster.away = [{ ...DESK, stopping: {} }]
    })
    expect(at(w, "stops").text()).toContain(said)
    await at(w, "keep").trigger("click")
    await flushPromises()
    expect(sessionAPI.keepActive).toHaveBeenCalledWith("g1")
    expect(at(w, "stops").exists()).toBe(false)
  })

  it("lists what was typed for the session, and takes it back", async () => {
    const typed_at = DESK.since / 1000
    const held = [
      { event_id: "a", creature_id: "c1", content: "Write it", machine: "desk", typed_at },
      {
        event_id: "b",
        creature_id: "c2",
        content: [{ type: "text", text: "And send it" }],
        machine: "desk",
        typed_at,
      },
    ]
    terrariumAPI.waitingInputs.mockImplementation(async () => ({ inputs: [...held] }))
    terrariumAPI.withdrawInput.mockImplementation(async () => held.shift())
    const w = notice(["lab-pc"], { sessionId: "g1" })
    await flushPromises()
    const rows = () => at(w, "waiting").findAll("li")
    const since = `waits for desk since ${momentLabel(DESK.since, "en")}`
    expect(rows().map((row) => row.text())).toEqual([`Write it${since}`, `And send it${since}`])
    await rows()[0].find("button").trigger("click")
    await flushPromises()
    expect(terrariumAPI.withdrawInput).toHaveBeenCalledWith("g1", "c1", "a")
    expect(rows()).toHaveLength(1)

    expect(at(notice(["lab-pc"], { sessionId: "g1", strip: true }), "waiting").exists()).toBe(false)
  })

  it("lets one choose between several machines, never the away or a silent one", async () => {
    const w = notice(["desk", "lab-pc", "mute", "workshop"])
    useClusterStore().silent = ["mute"]
    await flushPromises()
    expect(
      at(w, "target")
        .findAll("option")
        .map((o) => o.text()),
    ).toEqual(["lab-pc", "workshop"])
    await at(w, "target").setValue("workshop")
    await at(w, "resume").trigger("click")
    expect(createSession.mock.calls[0][0].onNode).toBe("workshop")
  })

  it("says to wait when no other machine is there, and offers what was saved", async () => {
    const w = notice([])
    expect(at(w, "resume").exists()).toBe(false)
    expect(at(w, "hint").text()).toContain("No other machine is connected")
    await at(w, "read").trigger("click")
    expect(useTabsStore().activeTab).toMatchObject({ kind: "session-viewer", name: "g1" })
  })

  it("shows the pearl the user came for from the saved copy, and the conversation from there", async () => {
    useWantedPearl().want("g1", { pearlId: "w1", creature: "alice" })
    const made = { pearl_id: "w1", title: "Plan", kind: "page", number: 3, html: "<p>noon</p>" }
    pearlsAPI.saved.mockResolvedValue(made)
    const w = notice([], { sessionId: "g1" })
    const read = async () => {
      await at(w, "read").trigger("click")
      await vi.dynamicImportSettled()
      await flushPromises()
    }
    await read()
    const asked = { session: "g1", creature: "alice", pearl_id: "w1" }
    expect(pearlsAPI.saved).toHaveBeenCalledWith(asked)
    expect(w.text()).toContain("Version 3")
    expect(w.get("[data-test='frame']").text()).toBe("<p>noon</p>")
    await w.get("[data-test='saved-pearl-back']").trigger("click")
    expect(at(w, "sentence").text()).toContain("desk is away")
    await read()
    await w.get("[data-test='saved-pearl-conversation']").trigger("click")
    expect(useTabsStore().activeTab).toMatchObject({ kind: "session-viewer", name: "g1" })
    expect(useSessionDetailStore("g1").activeTab).toBe("conv")
  })

  it("a silent machine is still connected: it is named, and nothing is moved", () => {
    const w = notice(["desk", "lab-pc"], { machine: { nodeId: "desk", silent: true }, strip: true })
    expect(at(w, "sentence").text()).toBe("desk does not answer right now.")
    expect(at(w, "resume").exists()).toBe(false)
  })

  it("says why a resume failed and lets one try again", async () => {
    createSession.mockRejectedValue({ response: { data: { detail: "disk full" } } })
    const w = notice(["lab-pc"])
    await at(w, "resume").trigger("click")
    await flushPromises()
    expect(ElMessage.error).toHaveBeenCalledWith(expect.stringContaining("disk full"))
    expect(at(w, "resume").attributes("disabled")).toBeUndefined()
  })
})
