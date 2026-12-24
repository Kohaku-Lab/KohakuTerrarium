import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { ElButton } from "element-plus"
import { expect, it, vi } from "vitest"

const server = vi.hoisted(() => ({ old: [], disk: () => ({}) }))
vi.mock("@/platform/api/api", () => {
  const lists = {
    "/sessions/old-files": () => ({ items: server.old, bytes: 0 }),
    "/sessions/left-files": () => ({ items: [], files: 0, bytes: 0 }),
    "/app/old-copies": () => ({ items: [], bytes: 0 }),
  }
  const post = async (url, { ids }) => {
    server.old = server.old.filter((item) => !ids.includes(item.id))
    return { data: { items: server.old, bytes: 0, kept: [] } }
  }
  const api = { get: async (url) => ({ data: lists[url]() }), post }
  return { default: api, statsAPI: { diskUsage: async () => server.disk() } }
})

import FilesSection from "./FilesSection.vue"

it("shows what saved sessions take on the disk, and less once old files are deleted", async () => {
  setActivePinia(createPinia())
  server.old = [{ id: "a", name: "ann", title: "", bytes: 1, last_active: "" }]
  server.disk = () => {
    const old_bytes = server.old.length * 5 * 1024 * 1024
    const rest = { session_bytes: 3 * 1024 * 1024, search_bytes: 1024 * 1024, artifacts_bytes: 0 }
    return { count: 7, ...rest, old_bytes, total_bytes: old_bytes + 4 * 1024 * 1024 }
  }
  const stubs = ["FoldersGroup", "LogFilesGroup", "AdvancedPanel", "SettingsFold"]
  const wrapper = mount(FilesSection, {
    global: { components: { ElButton }, stubs: Object.fromEntries(stubs.map((n) => [n, true])) },
  })
  await flushPromises()
  const space = () => wrapper.get('[data-test="disk-space"]')
  const amounts = () =>
    space()
      .findAll("dd")
      .map((one) => parseFloat(one.text()))
  expect(amounts()).toEqual([3, 5, 1])
  expect(space().get("[data-row-status]").text()).toMatch(/7 .*9/)

  await wrapper.get('[data-test="stored-list"]').trigger("click")
  await wrapper.get('[data-test="stored-one"]').trigger("click")
  await flushPromises()
  expect(amounts()).toEqual([3, 1])
  expect(space().get("[data-row-status]").text()).toMatch(/7 .*4/)
})
