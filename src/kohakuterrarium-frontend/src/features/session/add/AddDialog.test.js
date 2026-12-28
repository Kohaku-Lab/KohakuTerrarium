import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"
import { reactive } from "vue"

import AddDialog from "./AddDialog.vue"
import ChipToggles from "./ChipToggles.vue"
import { PHONE_INSTANCE, mountInSession } from "@/features/session/testing/phoneHost"
import { addApi } from "@/state/sessions/adding/runAddPlan"

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
})

const open = (props, instance = PHONE_INSTANCE) =>
  mountInSession(AddDialog, {
    props,
    instance,
    stubs: { ConfigPicker: true, LocalPathField: true, "el-select": true, "el-option": true },
  }).wrapper
const chosen = (wrapper) => wrapper.findAllComponents(ChipToggles).map((c) => c.props("modelValue"))

it("lets everybody in the session talk in a new channel until somebody is taken off", async () => {
  const wrapper = open({ kind: "channel" })
  expect(chosen(wrapper)).toEqual([
    ["worker", "lead"],
    ["worker", "lead"],
  ])
  await wrapper.find('[data-test="chip-worker"]').trigger("click")
  expect(chosen(wrapper)[0]).toEqual(["lead"])
  await wrapper.find('[data-test="add-name"]').setValue("findings")
  const steps = wrapper.findAll('[data-test="add-step"]').map((s) => s.text())
  expect(steps).toHaveLength(3)
  expect(steps[1]).not.toContain("worker")
  expect(steps[2]).toMatch(/worker, lead/)
  await wrapper.find('[data-test="add-kind-creature"]').trigger("click")
  await wrapper.find('[data-test="add-kind-channel"]').trigger("click")
  expect(chosen(wrapper)[0]).toEqual(["worker", "lead"])
})

it("puts a new creature into the channel it is added from, else into the first one, both ways", async () => {
  const joining = open({ kind: "creature", channel: "notes" })
  await joining.find('[data-test="add-wiring-toggle"]').trigger("click")
  expect(chosen(joining)).toEqual([["notes"], ["notes"], []])
  const alone = open({ kind: "creature" })
  await alone.find('[data-test="add-wiring-toggle"]').trigger("click")
  expect(chosen(alone)).toEqual([["tasks"], ["tasks"], []])
})

it("folds the wiring into a line that offers the channels there are, and stays open once opened", async () => {
  const wrapper = open({ kind: "creature" })
  expect(chosen(wrapper)).toEqual([])
  expect(wrapper.find('[data-test="add-wiring-told"]').text()).toContain("#tasks")
  await wrapper.find('[data-test="add-wiring-toggle"]').trigger("click")
  await wrapper.find('[data-test="chip-tasks"]').trigger("click")
  expect(chosen(wrapper)[0]).toEqual([])
  expect(wrapper.find('[data-test="add-wiring-told"]').text()).toMatch(/#tasks/)
  await wrapper.find('[data-test="add-kind-inline"]').trigger("click")
  expect(chosen(wrapper)[0]).toEqual(["tasks"])
  await wrapper.find('[data-test="chip-tasks"]').trigger("click")
  await wrapper.find('[data-test="add-wiring-toggle"]').trigger("click")
  expect(chosen(wrapper)).toEqual([])
  expect(wrapper.find('[data-test="add-wiring-told"]').text()).toContain("#tasks")
})

it("does not take what it just added itself for a name that is taken, also when a later step fails", async () => {
  const session = reactive({ ...PHONE_INSTANCE, creatures: [{ name: "lead" }], channels: [] })
  const wrapper = open({ kind: "inline" }, session)
  await wrapper.find('[data-test="add-name"]').setValue("reviewer")
  await wrapper.find('[data-test="add-yaml"]').setValue("system_prompt: hi")
  const steps = () => wrapper.findAll('[data-test="add-step"]').map((s) => s.text())
  const errors = () => wrapper.findAll(".text-coral").map((one) => one.text())
  const before = steps()
  vi.spyOn(addApi, "addCreature").mockImplementation(async (_sid, { name }) => {
    session.creatures.push({ name })
    return { creature_id: name }
  })
  vi.spyOn(addApi, "addChannel").mockImplementation(async (_sid, name) => {
    session.channels.push({ name, direct: false })
  })
  let refuse
  vi.spyOn(addApi, "wire").mockReturnValue(new Promise((_, no) => (refuse = no)))
  await wrapper.find('[data-test="add-submit"]').trigger("click")
  await flushPromises()
  expect(session.channels).toHaveLength(1)
  expect([errors(), steps(), chosen(wrapper)]).toEqual([[], before, []])
  refuse(new Error("the line is gone"))
  await flushPromises()
  expect(errors()).toEqual([expect.stringContaining("the line is gone")])
  expect(wrapper.find('[data-test="add-submit"]').attributes("disabled")).toBeUndefined()
  expect(steps().length).toBeLessThan(before.length)
})
