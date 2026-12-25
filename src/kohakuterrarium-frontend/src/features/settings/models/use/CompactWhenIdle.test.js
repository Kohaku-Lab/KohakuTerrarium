import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const server = vi.hoisted(() => ({ tokens: 0, refuses: false }))
vi.mock("@/platform/api/api", () => ({
  settingsAPI: {
    getCompactIdle: async () => ({ tokens: server.tokens, default: 100000 }),
    saveCompactIdle: async (tokens) => {
      if (server.refuses) throw new Error("no")
      return { tokens: (server.tokens = tokens), default: 100000 }
    },
  },
}))

import CompactWhenIdle from "./CompactWhenIdle.vue"

const field = { props: ["modelValue"], emits: ["update:modelValue", "change"], template: "<i />" }
async function open() {
  const stubs = { ElInputNumber: { ...field }, ElSwitch: { ...field } }
  const row = mount(CompactWhenIdle, { global: { stubs } })
  await flushPromises()
  const part = (name) => row.findComponent(`[data-test="${name}"]`)
  const set = async (name, value) => {
    part(name).vm.$emit("update:modelValue", value)
    part(name).vm.$emit("change", value)
    await flushPromises()
  }
  const shown = () => [
    part("compact-idle").props("modelValue"),
    part("compact-idle-tokens").exists() && part("compact-idle-tokens").props("modelValue"),
  ]
  return { set, shown }
}

beforeEach(() => {
  setActivePinia(createPinia())
  Object.assign(server, { tokens: 0, refuses: false })
})

it("is off until it is switched on, starts with the usual number and keeps the one typed", async () => {
  const { set, shown } = await open()
  expect(shown()).toEqual([false, false])
  await set("compact-idle", true)
  expect(shown()).toEqual([true, 100000])
  await set("compact-idle-tokens", 250000)
  expect(server.tokens).toBe(250000)
  await set("compact-idle", false)
  expect(server.tokens).toBe(0)
  expect(shown()).toEqual([false, false])
})

it("goes back to what is stored when the field is emptied or the server refuses", async () => {
  server.tokens = 80000
  const { set, shown } = await open()
  await set("compact-idle-tokens", null)
  expect(shown()).toEqual([true, 80000])
  server.refuses = true
  await set("compact-idle-tokens", 90000)
  expect(shown()).toEqual([true, 80000])
})
