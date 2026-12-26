import { flushPromises, mount } from "@vue/test-utils"
import { ElMessageBox } from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const registry = vi.hoisted(() => ({ newer: vi.fn(), updateAll: vi.fn() }))
vi.mock("@/platform/api/api", () => ({ registryAPI: registry }))
const feed = vi.hoisted(() => ({ tell: {} }))
vi.mock("@/platform/ws/serverChanges/feed", () => ({
  watchKind: (kind, subscriber) => {
    feed.tell[kind] = subscriber
    return () => {}
  },
}))

import "@/features/catalog/newer/updateTold"
import { useAuthStore } from "@/platform/hosts/auth"
import NewerPackagesLine from "./NewerPackagesLine.vue"

const some = (...names) => ({ packages: names.map((name) => ({ name, version: "2.0" })) })

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
})

async function open() {
  const wrapper = mount(NewerPackagesLine)
  await flushPromises()
  const part = (name) => wrapper.find(`[data-test=newer-packages${name}]`)
  return { part, press: (name) => part(name).trigger("click") }
}

it("names what is newer, updates all of it with one press and says what became of it", async () => {
  registry.newer.mockResolvedValue(some("a", "b", "c", "d"))
  const { part, press } = await open()
  expect(part("").text()).toMatch(/a 2\.0, b 2\.0, c 2\.0.*1 more/)
  const told = vi.spyOn(ElMessageBox, "alert").mockResolvedValue()
  registry.updateAll.mockResolvedValue({ updated: 4, lines: [{ text: "after its next start" }] })
  registry.newer.mockResolvedValue(some())
  await press("-update")
  await vi.waitFor(() => expect(told).toHaveBeenCalled())
  await flushPromises()
  expect(told.mock.calls[0][0]).toContain("next start")
  expect(part("").exists()).toBe(false)
})

it("stays away once put off, until something else is newer, and from who may not update", async () => {
  registry.newer.mockResolvedValue(some("a"))
  const { part, press } = await open()
  await press("-later")
  expect(part("").exists()).toBe(false)
  expect((await open()).part("").exists()).toBe(false)
  registry.newer.mockResolvedValue(some("a", "b"))
  feed.tell.packages.changed()
  await flushPromises()
  const again = await open()
  expect(again.part("").exists()).toBe(true)
  vi.spyOn(useAuthStore(), "mayChangeHost", "get").mockReturnValue(false)
  expect((await open()).part("").exists()).toBe(false)
})
