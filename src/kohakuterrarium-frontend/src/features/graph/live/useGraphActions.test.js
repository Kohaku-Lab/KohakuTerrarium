import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", () => ({
  runtimeGraphAPI: { snapshot: vi.fn(() => Promise.resolve({ graphs: [] })) },
  sessionAPI: {
    removeCreature: vi.fn(),
    setSpawnBudget: vi.fn(),
    addCreature: vi.fn(),
    stopActive: vi.fn(),
  },
  terrariumAPI: {
    wireCreature: vi.fn(),
    unwireCreature: vi.fn(),
    joinByChannel: vi.fn(),
    connect: vi.fn(),
    addChannel: vi.fn(),
    removeChannel: vi.fn(),
    updateChannel: vi.fn(),
    interruptCreature: vi.fn(),
    startCreature: vi.fn(),
    stopCreature: vi.fn(),
    sendToChannel: vi.fn(),
  },
  wiringAPI: { addOutput: vi.fn(), removeOutput: vi.fn() },
}))

import { sessionAPI, terrariumAPI, wiringAPI } from "@/platform/api/api"
import { useNotificationsStore } from "@/state/attention/notifications"

import { connectionIntent, useGraphActions } from "./useGraphActions"

const creature = (id, sessionId = "g1") => ({
  id,
  kind: "creature",
  creature: { id, name: id, sessionId },
})
const channel = (name, sessionId = "g1") => ({
  id: `ch:${sessionId}:${name}`,
  kind: "channel",
  channel: { id: `ch:${sessionId}:${name}`, name, sessionId },
})

function makeView(extra = {}) {
  return { isSample: false, model: { creatures: [{ id: "b", sessionId: "g1" }] }, ...extra }
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
})

describe("connectionIntent", () => {
  it("maps each port and target pair to one intent", () => {
    expect(connectionIntent(creature("a"), "send", channel("x"))).toBe("send")
    expect(connectionIntent(channel("x"), "out", creature("a"))).toBe("listen")
    expect(connectionIntent(creature("a"), "wire", creature("b"))).toBe("wire")
    expect(connectionIntent(creature("a"), "send", creature("b"))).toBe("bridge")
  })
})

describe("graph actions", () => {
  it("asks for one creature and one direction on another session's channel", async () => {
    terrariumAPI.joinByChannel.mockResolvedValue({ session_id: "g2", merged: true })
    const actions = useGraphActions(makeView())
    await actions.connect("listen", channel("x", "g2"), creature("a", "g1"))
    const pulled = expect.objectContaining({ id: "a", sessionId: "g1" })
    expect(terrariumAPI.joinByChannel.mock.calls).toEqual([["g2", "x", pulled, "listen"]])
    expect(terrariumAPI.wireCreature).not.toHaveBeenCalled()
  })

  it("says that a channel to another machine is not heard yet", async () => {
    terrariumAPI.connect.mockResolvedValue({ channel: "a_to_b", not_heard_yet: "a_to_b" })
    terrariumAPI.wireCreature.mockResolvedValue({ status: "wired", not_heard_yet: "x" })
    const actions = useGraphActions(makeView())
    await actions.connect("bridge", creature("a"), creature("b"))
    await actions.setMembership({ id: "b", sessionId: "g1" }, "x", "none", "listen")
    const told = useNotificationsStore().toasts.filter((one) => one.level === "info")
    expect(told.map((one) => /a_to_b|\bx\b/.exec(one.body)?.[0]).sort()).toEqual(["a_to_b", "x"])
  })

  it("says which machines did not get a posted message", async () => {
    terrariumAPI.sendToChannel.mockResolvedValue({ message_id: "m", held_for: ["desk"] })
    const actions = useGraphActions(makeView())
    expect(await actions.postToChannel(channel("x").channel, "hi")).toBeTruthy()
    expect(useNotificationsStore().toasts.map((note) => note.title)).toEqual([
      expect.stringContaining("Not on desk yet"),
    ])
  })

  it("wires within one session without merging", async () => {
    const actions = useGraphActions(makeView())
    await actions.connect("send", creature("a"), channel("x"))
    expect(terrariumAPI.joinByChannel).not.toHaveBeenCalled()
    expect(terrariumAPI.wireCreature).toHaveBeenCalledWith("g1", "a", "x", "send")
  })

  it("creates an output wire by creature id with content forwarded", async () => {
    const actions = useGraphActions(makeView())
    await actions.connect("wire", creature("a"), creature("b"))
    expect(wiringAPI.addOutput).toHaveBeenCalledWith(
      "g1",
      "a",
      expect.objectContaining({ to: "b", with_content: true }),
    )
  })

  it("puts a creature on the channel the new way before it takes the old one off", async () => {
    const asked = []
    terrariumAPI.wireCreature.mockImplementation(async (...at) => asked.push(["on", at.at(-1)]))
    terrariumAPI.unwireCreature.mockImplementation(async (...at) => asked.push(["off", at.at(-1)]))
    const actions = useGraphActions(makeView())
    await actions.setMembership({ id: "b", sessionId: "g1" }, "x", "listen", "send")
    expect(asked).toEqual([
      ["on", "send"],
      ["off", "listen"],
    ])
  })

  it("removes both directions of a send+listen membership", async () => {
    const actions = useGraphActions(makeView())
    await actions.removeEdge({
      kind: "channel",
      mode: "both",
      sessionId: "g1",
      source: "a",
      channelName: "x",
    })
    expect(terrariumAPI.unwireCreature.mock.calls).toEqual([
      ["g1", "a", "x", "send"],
      ["g1", "a", "x", "listen"],
    ])
  })

  it("replaces a wire to change its options", async () => {
    const actions = useGraphActions(makeView())
    await actions.updateWire(
      { kind: "wire", sessionId: "g1", source: "a", target: "b", edgeId: "w1" },
      { withContent: false, prompt: "hi" },
    )
    expect(wiringAPI.removeOutput).toHaveBeenCalledWith("g1", "a", "w1")
    expect(wiringAPI.addOutput).toHaveBeenCalledWith(
      "g1",
      "a",
      expect.objectContaining({ to: "b", with_content: false, prompt: "hi" }),
    )
  })

  it("reverses a wire, keeping its payload and prompt", async () => {
    const actions = useGraphActions(makeView())
    await actions.reverseWire({
      kind: "wire",
      sessionId: "g1",
      source: "a",
      target: "b",
      edgeId: "w1",
      withContent: false,
      prompt: "check this",
    })
    expect(wiringAPI.removeOutput).toHaveBeenCalledWith("g1", "a", "w1")
    expect(wiringAPI.addOutput).toHaveBeenCalledWith(
      "g1",
      "b",
      expect.objectContaining({ to: "a", with_content: false, prompt: "check this" }),
    )
  })

  it("wires a freshly added creature from its upstream when asked", async () => {
    sessionAPI.addCreature.mockResolvedValue({ creature_id: "new1" })
    const actions = useGraphActions(makeView())
    await actions.addCreature("g1", { name: "n", configPath: "/c", wireFrom: "a" })
    expect(sessionAPI.addCreature).toHaveBeenCalledWith(
      "g1",
      expect.objectContaining({ name: "n", configPath: "/c" }),
    )
    expect(wiringAPI.addOutput).toHaveBeenCalledWith(
      "g1",
      "a",
      expect.objectContaining({ to: "new1" }),
    )
  })

  it("does not call a creature failed whose machine was lost before it answered", async () => {
    const data = { code: "add_cut_off", machine: "box", detail: "It may be there." }
    sessionAPI.addCreature.mockRejectedValue({ response: { status: 502, data } })
    await useGraphActions(makeView()).addCreature("g1", { name: "x", configPath: "x" })
    const [toast] = useNotificationsStore().toasts
    expect(toast.title).toBe("Connection to box broke")
    expect(toast.body).toBe("It may be there.")
  })

  it("reports a failed call as an error toast and resolves null", async () => {
    sessionAPI.removeCreature.mockRejectedValue({ response: { data: { detail: "privileged" } } })
    const actions = useGraphActions(makeView())
    const result = await actions.removeCreature({ id: "a", sessionId: "g1" })
    expect(result).toBeNull()
    const toast = useNotificationsStore().toasts.at(-1)
    expect(toast).toMatchObject({ level: "error", body: "privileged" })
  })

  it("says which creatures go only when their machine is back", async () => {
    const waiting = [
      { name: "kid", machine: "desk" },
      { name: "cub", machine: "desk" },
    ]
    sessionAPI.removeCreature.mockResolvedValue({ status: "removed", waiting })
    const actions = useGraphActions(makeView())
    await actions.removeCreature({ id: "a", sessionId: "g1" }, { subtree: true })
    const toast = useNotificationsStore().toasts.at(-1)
    expect(toast.level).toBe("info")
    expect(toast.title).toBe("kid, cub on desk: removed as soon as that machine is back")
  })

  it("says that a creature stops only when its machine is back", async () => {
    const store = useNotificationsStore()
    const actions = useGraphActions(makeView())
    terrariumAPI.stopCreature.mockResolvedValueOnce({ status: "stopped", waiting: [] })
    await actions.stop({ id: "a", sessionId: "g1" })
    expect(store.toasts).toHaveLength(0)
    const waiting = [{ name: "kid", machine: "desk" }]
    terrariumAPI.stopCreature.mockResolvedValueOnce({ status: "stopped", waiting })
    await actions.stop({ id: "a", sessionId: "g1" })
    expect(store.toasts.at(-1).title).toBe("kid on desk: stopped as soon as that machine is back")
  })

  const far = { id: "far", name: "far", sessionId: "g1", hostId: "desk", status: "away" }
  const farNode = { kind: "creature", creature: far }
  const wire = { kind: "wire", sessionId: "g1", source: "b", target: "far", edgeId: "w" }
  const lone = { ...far, id: "lone", name: "lone", sessionId: "g3" }

  it.each([
    ["a line to a channel", (a) => a.connect("send", farNode, channel("x"))],
    ["a line from a channel", (a) => a.connect("listen", channel("x"), farNode)],
    ["a wire to it", (a) => a.connect("wire", creature("b"), farNode)],
    ["a line to another creature", (a) => a.connect("bridge", farNode, creature("b"))],
    ["a cell of the bus", (a) => a.setMembership(far, "x", "none", "listen")],
    [
      "its membership taken off",
      (a) => a.removeEdge({ kind: "channel", mode: "both", sessionId: "g1", source: "far" }),
    ],
    ["the payload of a wire", (a) => a.updateWire(wire, { withContent: false })],
    ["a wire turned around", (a) => a.reverseWire(wire)],
    ["a new channel for it", (a) => a.addChannelFrom(far, "new")],
    ["a new creature that hears it", (a) => a.addCreature("g1", { name: "n", wireFrom: "far" })],
    ["a channel of a session without a machine", (a) => a.addChannel("g3", "new"), "lone"],
    ["closing one there", (a) => a.updateChannel(channel("x", "g3").channel, {}), "lone"],
    ["removing one there", (a) => a.removeChannel(channel("x", "g3").channel), "lone"],
    ["a line to one there", (a) => a.connect("send", creature("b"), channel("x", "g3")), "lone"],
  ])("says that %s has to wait for the machine, and asks nothing", async (_what, change, who) => {
    const creatures = [{ id: "b", name: "b", sessionId: "g1" }, far, lone]
    expect(await change(useGraphActions(makeView({ model: { creatures } })))).toBeFalsy()
    for (const group of [terrariumAPI, sessionAPI, wiringAPI])
      for (const asked of Object.values(group)) expect(asked).not.toHaveBeenCalled()
    expect(useNotificationsStore().toasts).toMatchObject([
      { level: "info", title: who || "far", body: "can be changed once desk is back" },
    ])
  })

  it("never touches the backend while showing sample data", async () => {
    const actions = useGraphActions(makeView({ isSample: true }))
    await actions.removeCreature({ id: "a", sessionId: "g1" })
    await actions.connect("send", creature("a"), channel("x"))
    expect(sessionAPI.removeCreature).not.toHaveBeenCalled()
    expect(terrariumAPI.wireCreature).not.toHaveBeenCalled()
  })
})
