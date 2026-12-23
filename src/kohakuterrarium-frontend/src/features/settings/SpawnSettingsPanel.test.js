import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const api = vi.hoisted(() => ({ getSpawn: vi.fn(), saveSpawn: vi.fn() }))
vi.mock("@/platform/api/api", () => ({ settingsAPI: api }))

import SpawnSettingsPanel from "./SpawnSettingsPanel.vue"

beforeEach(() => setActivePinia(createPinia()))

it("shows what each generation gets and keeps the shown value when saving fails", async () => {
  api.getSpawn.mockResolvedValue({ first: 16, ratio: 0.5 })
  const wrapper = mount(SpawnSettingsPanel)
  await flushPromises()
  const series = () => wrapper.find("[data-test='spawn-series']")
  expect(series().text()).toContain("16, 8, 4, 2, 1, 0")
  api.saveSpawn.mockRejectedValueOnce(new Error("no"))
  await wrapper.find("[data-test='spawn-first']").setValue("8")
  await flushPromises()
  expect(wrapper.find("[data-test='spawn-first']").element.value).toBe("16")
  api.saveSpawn.mockResolvedValueOnce({ first: "unlimited", ratio: 0.5 })
  await wrapper.find("[data-test='spawn-first']").setValue("unlimited")
  await flushPromises()
  expect(api.saveSpawn).toHaveBeenLastCalledWith({ first: "unlimited" })
  expect(series().exists()).toBe(false)
})
