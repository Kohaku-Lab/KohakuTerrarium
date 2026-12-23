import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/utils/api", () => ({ attachAPI: {}, nodesAPI: { labStatus: vi.fn() }, sessionAPI: {} }))
vi.mock("element-plus", () => ({ ElMessage: { error: vi.fn() } }))

import { ElMessage } from "element-plus"

import MachineNotice from "./MachineNotice.vue"
import { momentLabel } from "./useMachineTexts"
import { useClusterStore } from "@/stores/cluster"
import { useConversationsStore } from "@/stores/conversations"
import { useInstancesStore } from "@/stores/instances"
import { useTabsStore } from "@/stores/tabs"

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
