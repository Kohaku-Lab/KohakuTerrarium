import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const api = vi.hoisted(() => ({ goOn: vi.fn(async () => ({ going: true })) }))
vi.mock("@/platform/api/api", () => ({ terrariumAPI: api, ownNodeAPI: {} }))

import TurnNotices from "./TurnNotices.vue"
import { useNodeProcessStore } from "@/state/machines/nodeProcess"

const alice = (over = {}) => ({
  name: "alice",
  creature_id: "alice_1",
  home_node: "_host",
  turn_cut_off: false,
  ...over,
})
const show = (creature, props = {}) =>
  mount(TurnNotices, {
    props: { instance: { session_id: "s1", creatures: [creature] }, tabKey: "alice", ...props },
  })
const cutOff = (wrapper) => wrapper.find("[data-test='turn-cut-off']").exists()
const holdUp = (wrapper) => wrapper.find("[data-test='node-hold-up']").exists()

beforeEach(() => {
  setActivePinia(createPinia())
  api.goOn.mockClear()
})

it("offers to continue a turn that was cut off, once, and never by itself", async () => {
  expect(cutOff(show(alice()))).toBe(false)
  const wrapper = show(alice({ turn_cut_off: true }))
  expect(cutOff(wrapper)).toBe(true)
  await flushPromises()
  // Its words lead to the place and do not go on; whoever hears them hears that.
  const words = wrapper.get("button[data-test='turn-show-break']")
  expect(words.attributes("aria-label")).toContain(words.text())
  expect(words.attributes("aria-label")).not.toBe(words.text())
  await words.trigger("click")
  await flushPromises()
  expect(wrapper.emitted("showBreak")).toHaveLength(1)
  expect(api.goOn).not.toHaveBeenCalled()
  expect(cutOff(wrapper)).toBe(true)
  await wrapper.find("[data-test='turn-go-on']").trigger("click")
  await flushPromises()
  expect(api.goOn).toHaveBeenCalledWith("s1", "alice_1")
  expect(cutOff(wrapper)).toBe(false)
  // The details without the mark, and a later crash.
  await wrapper.setProps({ instance: { session_id: "s1", creatures: [alice()] } })
  await wrapper.setProps({
    instance: { session_id: "s1", creatures: [alice({ turn_cut_off: true })] },
  })
  expect(cutOff(wrapper)).toBe(true)
  await wrapper.setProps({ processing: true })
  expect(cutOff(wrapper)).toBe(false)
})

it("keeps the offer when the creature could not be asked", async () => {
  api.goOn.mockRejectedValueOnce(new Error("no"))
  const wrapper = show(alice({ turn_cut_off: true }))
  await wrapper.find("[data-test='turn-go-on']").trigger("click")
  await flushPromises()
  expect(cutOff(wrapper)).toBe(true)
})

it("says why creatures of this computer do not answer, not those of other machines", async () => {
  const here = show(alice(), { processing: true })
  const elsewhere = show(alice({ home_node: "worker-1" }), { processing: true })
  // Nobody waits for one that rests: the long step is that of another conversation.
  const rests = show(alice())
  const node = useNodeProcessStore()
  node.status = { separate: true, state: "busy" }
  await flushPromises()
  expect(holdUp(here)).toBe(true)
  expect(holdUp(elsewhere)).toBe(false)
  expect(holdUp(rests)).toBe(false)
  node.status = { separate: true, state: "restarting" }
  await flushPromises()
  expect(holdUp(rests)).toBe(true)
  node.status = { separate: true, state: "ready" }
  await flushPromises()
  expect(holdUp(here)).toBe(false)
})

it("says up to when the messages of a creature reach whose machine is away", () => {
  const kept = (over, props) => {
    const line = show(alice({ home_node: "desk", ...over }), props).find("[data-test='kept-as-of']")
    return line.exists() ? line.text() : ""
  }
  const awaySince = new Date().setHours(13, 1)
  const away = { status: "away", awaySince }
  expect(kept(away, { kept: true })).toMatch(/1:01.*desk/)
  expect(kept({ status: "away", awaySince: null }, { kept: true })).toContain("desk")
  expect(kept(away, { kept: false })).toBe("")
  expect(kept({ status: "idle" }, { kept: true })).toBe("")
})

it("says over the composer on which machine the session is not saved, and which does not answer", () => {
  const unsaved = { kind: "not_saved", error: "the disk is full" }
  const line = (props) => show(alice(), { unsaved, ...props }).find("[data-test='not-saved']")
  expect(line({ machine: "quarry" }).text()).toMatch(/quarry.*the disk is full/s)
  expect(line({}).text()).toContain("the disk is full")
  expect(line({ unsaved: null }).exists()).toBe(false)
  const silent = show(alice(), { machine: "quarry", silent: true })
  expect(silent.get("[data-test='machine-silent']").text()).toContain("quarry")
})
