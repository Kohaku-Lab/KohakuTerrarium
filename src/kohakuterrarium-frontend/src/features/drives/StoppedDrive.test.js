import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

const server = vi.hoisted(() => ({ rows: [], told: [] }))
vi.mock("@/platform/api/api", () => ({ sessionAPI: { listOpen: async () => server.rows } }))
vi.mock("@/features/drives/store/drivesApi", () => ({
  drivesAPI: {
    goOn: async (...args) => server.told.push(["go-on", ...args]),
    finish: async (...args) => server.told.push(["finish", ...args]),
  },
}))
vi.mock("element-plus", () => ({ ElMessage: { error: vi.fn() } }))

import { useConversationsStore } from "@/features/shell/store/conversations"
import WaitingList from "@/features/shell/waiting/WaitingList.vue"
import { _resetWaitingForTests, useWaiting } from "@/features/shell/waiting/useWaiting"
import { useLocaleStore } from "@/platform/i18n/locale"

const stop = (extra) => ({
  drive_id: "d1",
  creature: "watcher",
  creature_id: "c1",
  title: "Look for reports",
  reason: "turns",
  at: "2026-12-20T03:00:00+00:00",
  used: 40,
  limit: 40,
  text: "",
  last: "Nothing new.",
  asks: true,
  ...extra,
})

async function waitingWith(...stops) {
  server.rows = [
    { id: "s", runtime_id: "g1", is_live: true, title: "watcher", stopped_drives: stops },
  ]
  await useConversationsStore().fetchAll()
  const wrapper = mount(WaitingList)
  await vi.waitFor(() => expect(wrapper.find("[data-test=stopped-d1]").exists()).toBe(true))
  return wrapper
}

beforeEach(() => {
  setActivePinia(createPinia())
  _resetWaitingForTests()
  useLocaleStore().setLocale("en")
  server.told = []
})

describe("a drive that stopped, where the user decides", () => {
  it("says why and with what result, and leaves the list once it got more", async () => {
    const list = await waitingWith(stop())
    expect(list.text()).toContain("40 of 40 runs used")
    expect(list.text()).toContain("Nothing new.")
    expect(useWaiting().all.value.length).toBe(1)
    await list.get("[data-test=stopped-more]").setValue(5)
    await list.get("form").trigger("submit")
    await vi.waitFor(() => expect(useWaiting().all.value.length).toBe(0))
    expect(server.told).toEqual([["go-on", "g1", "d1", 5]])
    expect(list.find("[data-test=stopped-go-on]").exists()).toBe(false)
  })

  it("asks for minutes and gives seconds", async () => {
    const list = await waitingWith(stop({ reason: "time", used: 1800, limit: 1800 }))
    expect(list.get("[data-test=stopped-more]").element.value).toBe("30")
    await list.get("form").trigger("submit")
    await vi.waitFor(() => expect(server.told).toEqual([["go-on", "g1", "d1", 1800]]))
  })

  it("asks no number where no budget is used up, and can be called done", async () => {
    const list = await waitingWith(stop({ reason: "blocked", limit: null, used: null }))
    expect(list.find("[data-test=stopped-more]").exists()).toBe(false)
    await list.get("[data-test=stopped-finish]").trigger("click")
    await vi.waitFor(() => expect(useWaiting().all.value.length).toBe(0))
    expect(server.told).toEqual([["finish", "g1", "d1"]])
  })
})
