import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it } from "vitest"

import AddDialog from "./AddDialog.vue"
import ChipToggles from "./ChipToggles.vue"
import { mountInSession } from "@/features/session/testing/phoneHost"

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
})

const open = (props) =>
  mountInSession(AddDialog, {
    props,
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
