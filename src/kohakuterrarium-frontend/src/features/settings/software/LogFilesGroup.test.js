import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const api = vi.hoisted(() => ({ getLogs: vi.fn(), saveLogs: vi.fn() }))
vi.mock("@/platform/api/api", () => ({ settingsAPI: api }))

import LogFilesGroup from "./LogFilesGroup.vue"

const ElInputNumber = {
  props: ["modelValue"],
  emits: ["update:modelValue", "change"],
  template: `<input :value="modelValue" />`,
}
const show = async () => {
  const wrapper = mount(LogFilesGroup, { global: { stubs: { ElInputNumber } } })
  await flushPromises()
  return wrapper
}
const type = async (wrapper, value) => {
  const field = wrapper.findComponent(ElInputNumber)
  field.vm.$emit("update:modelValue", value)
  field.vm.$emit("change", value)
  await flushPromises()
}
const shown = (wrapper) => wrapper.findComponent(ElInputNumber).props("modelValue")

beforeEach(() => {
  vi.resetAllMocks()
  setActivePinia(createPinia())
  api.getLogs.mockResolvedValue({ keep_days: 30 })
})

it("stores the number that was typed, and says that 0 keeps all", async () => {
  const wrapper = await show()
  expect(shown(wrapper)).toBe(30)
  expect(wrapper.find("[data-row-status]").exists()).toBe(false)
  api.saveLogs.mockResolvedValue({ keep_days: 0 })
  await type(wrapper, 0)
  expect(api.saveLogs).toHaveBeenCalledWith({ keep_days: 0 })
  expect(wrapper.find("[data-row-status]").exists()).toBe(true)
})

it("goes back to the stored number when the field is emptied or the server refuses", async () => {
  const wrapper = await show()
  await type(wrapper, null)
  expect(api.saveLogs).not.toHaveBeenCalled()
  expect(shown(wrapper)).toBe(30)
  api.saveLogs.mockRejectedValue(new Error("no"))
  await type(wrapper, 7)
  expect(shown(wrapper)).toBe(30)
})

it("shows nothing for a server without the setting", async () => {
  api.getLogs.mockRejectedValue(new Error("404"))
  expect((await show()).findComponent(ElInputNumber).exists()).toBe(false)
})
