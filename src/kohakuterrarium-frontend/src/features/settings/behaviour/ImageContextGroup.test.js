import { flushPromises, mount } from "@vue/test-utils"
import { ElMessage } from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { expect, it, vi } from "vitest"

const file = vi.hoisted(() => ({ content: "", refuses: false }))
vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  settingsAPI: {
    readConfigFile: async () => {
      if (file.refuses) throw new Error("refused")
      return { content: file.content }
    },
    writeConfigFile: async (_name, content) => {
      if (file.refuses) throw new Error("refused")
      file.content = content
    },
  },
}))

import ImageContextGroup from "./ImageContextGroup.vue"

const ElInputNumber = {
  props: ["modelValue"],
  emits: ["update:modelValue", "change"],
  template: "<input :value='modelValue' />",
}
async function open() {
  setActivePinia(createPinia())
  const group = mount(ImageContextGroup, { global: { stubs: { ElInputNumber } } })
  await flushPromises()
  return group
}

it("keeps a number as soon as it is chosen, and shows the stored one after a refusal", async () => {
  vi.spyOn(ElMessage, "error").mockImplementation(() => {})
  vi.spyOn(ElMessage, "success").mockImplementation(() => {})
  file.refuses = true
  expect((await open()).findComponent(ElInputNumber).exists()).toBe(false)
  file.refuses = false
  const field = (await open()).findComponent(ElInputNumber)
  const enter = async (count) => {
    field.vm.$emit("update:modelValue", count)
    field.vm.$emit("change", count)
    await flushPromises()
    return field.props("modelValue")
  }
  expect(field.props("modelValue")).toBe(50)
  expect(await enter(75)).toBe(75)
  expect(JSON.parse(file.content)).toEqual({ count: 75 })
  expect(await enter(null)).toBe(75)
  file.refuses = true
  expect(await enter(20)).toBe(75)
  expect(JSON.parse(file.content)).toEqual({ count: 75 })
})
