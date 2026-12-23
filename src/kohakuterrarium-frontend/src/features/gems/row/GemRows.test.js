import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const { gems } = vi.hoisted(() => ({ gems: {} }))
vi.mock("@/features/gems/api", () => ({ gemsAPI: gems }))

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
  ])
  const says = (id) => wrapper.find(`[data-test="gem-row-${id}"]`).text()
  expect(says("a")).toContain("Working")
  expect(says("b")).toContain("Has news")
  expect(says("c")).toContain("In another KT")
  wrapper.unmount()
})

it("is not there on a server without Gems", async () => {
  gems.list.mockRejectedValue({ response: { status: 404 } })
  const wrapper = mount(GemRows)
  await flushPromises()
  expect(wrapper.find('[data-test="gem-rows"]').exists()).toBe(false)
  wrapper.unmount()
})
