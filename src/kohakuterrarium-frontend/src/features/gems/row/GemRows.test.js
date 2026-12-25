import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const { gems } = vi.hoisted(() => ({ gems: {} }))
vi.mock("@/features/gems/api", () => ({ gemsAPI: gems }))

import { useNodeProcessStore } from "@/features/cluster/store/nodeProcess"
import GemRows from "@/features/gems/row/GemRows.vue"
import { fakeGemsAPI, gemRow } from "@/features/gems/testing"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

async function rows(list, props = {}) {
  gems.list.mockImplementation(async () => list)
  const wrapper = mount(GemRows, { props })
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  setActivePinia(createPinia())
  Object.assign(gems, fakeGemsAPI())
})

it("without a Gem leads to the setup", async () => {
  const wrapper = await rows([])
  const openTab = vi.spyOn(useTabsStore(), "openTab")
  await wrapper.find('[data-test="gem-row-new"]').trigger("click")
  expect(openTab).toHaveBeenCalledWith({ kind: "gem", id: "gem" })
  wrapper.unmount()
})

it("says of each Gem what matters most now", async () => {
  const wrapper = await rows([
    gemRow({ id: "a", state: "working", unopened_results: 2 }),
    gemRow({ id: "b", unopened_results: 1 }),
    gemRow({ id: "c", state: "elsewhere" }),
    gemRow({ id: "d", state: "working", questions: [{ id: "q" }] }),
  ])
  const says = (id) => wrapper.find(`[data-test="gem-row-${id}"]`).text()
  expect(says("a")).toContain("Working")
  expect(says("b")).toContain("Has news")
  expect(says("c")).toContain("In another KT")
  expect(says("d")).toContain("waits for you")
  wrapper.unmount()
})

it("folds a long list in the sidebar, but never one that waits for the user", async () => {
  const list = [..."abcdefgh"].map((id) => gemRow({ id }))
  list[6].questions = [{ id: "q" }]
  list[7].unopened_results = 1
  const wrapper = await rows(list)
  const shown = () =>
    wrapper
      .findAll('[data-test^="gem-row-"]')
      .map((one) => one.attributes("data-test").at(-1))
      .join("")
  expect(shown()).toBe("abcdeg")
  expect(wrapper.find('[data-test="gem-rows-more"]').text()).toMatch(/2 more.*Has news/)
  await wrapper.find('[data-test="gem-rows-more"]').trigger("click")
  expect(shown()).toBe("abcdefgh")
  wrapper.unmount()
  const touch = await rows(list, { touch: true })
  expect(touch.findAll('[data-test^="gem-row-"]')).toHaveLength(8)
  touch.unmount()
})

it("gives a tab that was opened by its address the name of the Gem", async () => {
  const tabs = useTabsStore()
  tabs.openTab({ kind: "gem", id: "gem:a" })
  const wrapper = await rows([gemRow({ id: "a", name: "Jade" })])
  expect(tabs.byId["gem:a"].name).toBe("Jade")
  wrapper.unmount()
})

it("says when the stopped process of the creatures is tried again, not when the Gem would wake", async () => {
  const wrapper = await rows([gemRow({ id: "a", state: "working" }), gemRow({ id: "b" })])
  const at = new Date(2026, 0, 5, 14, 20).getTime() / 1000
  useNodeProcessStore().status = { separate: true, state: "stopped", next_try: at }
  await flushPromises()
  for (const id of ["a", "b"])
    expect(wrapper.find(`[data-test="gem-row-${id}"]`).text()).toContain("Tries again 14:20")
  wrapper.unmount()
})

it("says so too on a page that was opened while the process is stopped", async () => {
  gems.list.mockRejectedValue({ response: { status: 503 } })
  const at = new Date(2026, 0, 5, 14, 20).getTime() / 1000
  useNodeProcessStore().status = { separate: true, state: "stopped", next_try: at }
  const wrapper = mount(GemRows)
  await flushPromises()
  expect(wrapper.text()).toBe("GemsTries again 14:20")
  wrapper.unmount()
})

it("is not there on a server without Gems", async () => {
  gems.list.mockRejectedValue({ response: { status: 404 } })
  const wrapper = mount(GemRows)
  await flushPromises()
  expect(wrapper.find('[data-test="gem-rows"]').exists()).toBe(false)
  wrapper.unmount()
})
