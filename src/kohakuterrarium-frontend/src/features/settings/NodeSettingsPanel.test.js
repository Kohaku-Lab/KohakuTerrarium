import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const api = vi.hoisted(() => ({
  getNode: vi.fn(),
  saveNode: vi.fn(),
  restart: vi.fn(),
  losses: vi.fn(),
}))
vi.mock("@/platform/api/api", () => ({ settingsAPI: api, ownNodeAPI: api }))
const host = vi.hoisted(() => ({ mayChangeHost: false }))
vi.mock("@/platform/hosts/auth", () => ({ useAuthStore: () => host }))

import NodeSettingsPanel from "./NodeSettingsPanel.vue"
import RestartCreatures from "@/features/settings/behaviour/RestartCreatures.vue"
import { useNodeProcessStore } from "@/state/machines/nodeProcess"

const ElRadioGroup = {
  emits: ["update:modelValue"],
  template: `<div @choose="$emit('update:modelValue', 'separate')"><slot /></div>`,
}
const view = (over = {}) => ({
  process: "same",
  can_separate: true,
  from_environment: null,
  ...over,
})
const show = async (settings) => {
  api.getNode.mockResolvedValue(settings)
  const wrapper = mount(NodeSettingsPanel, { global: { stubs: { ElRadioGroup, ElRadio: true } } })
  await flushPromises()
  return wrapper
}
const has = (wrapper, name) => wrapper.find(`[data-test='${name}']`).exists()

beforeEach(() => setActivePinia(createPinia()))

it("says that a changed choice waits for the next start", async () => {
  const wrapper = await show(view())
  expect(has(wrapper, "node-next")).toBe(false)
  api.saveNode.mockResolvedValue(view({ process: "separate" }))
  await wrapper.find("[data-test='node-process']").trigger("choose")
  await flushPromises()
  expect(api.saveNode).toHaveBeenCalledWith({ process: "separate" })
  expect(has(wrapper, "node-next")).toBe(true)
})

it("restarts creatures in a process of their own and names what stayed closed", async () => {
  api.losses.mockResolvedValue([{ kind: "line", creature: "alice", name: "npm run dev" }])
  const wrapper = mount(RestartCreatures)
  expect(has(wrapper, "node-restart")).toBe(false)
  const node = useNodeProcessStore()
  node.status = { separate: true, state: "ready", left_out: ["alice_1"] }
  await flushPromises()
  expect(wrapper.text()).toContain("alice_1")
  expect(wrapper.text()).toContain("npm run dev")
  api.restart.mockResolvedValue({ separate: true, state: "restarting", left_out: [] })
  await wrapper.find("[data-test='node-restart']").trigger("click")
  await flushPromises()
  expect(node.holdUp).toBe("restarting")
})
