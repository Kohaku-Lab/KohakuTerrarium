import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const { gems, symbionts } = vi.hoisted(() => ({ gems: {}, symbionts: { list: vi.fn() } }))
vi.mock("@/features/gems/api", () => ({ gemsAPI: gems }))
vi.mock("@/features/symbionts/api", () => ({ symbiontsAPI: symbionts }))

import EarlyRows from "@/features/shell/rail/EarlyRows.vue"
import { GemRows } from "@/features/gems/lazy"
import { fakeGemsAPI, gemRow } from "@/features/gems/testing"
import { SymbiontRows } from "@/features/symbionts/lazy"
import { loadView } from "@/platform/pageVersion/lazyView"

beforeEach(() => {
  localStorage.clear()
  Object.assign(gems, fakeGemsAPI())
  symbionts.list.mockResolvedValue({ symbionts: [], invitations: [] })
})

/** How many rows the Gems take before and after the server has answered. */
async function rowsOfGems(answer) {
  setActivePinia(createPinia())
  gems.list.mockImplementation(answer)
  const wrapper = mount(EarlyRows)
  const kept = () => wrapper.find('[data-test="kept-place-gems"]')
  const before = kept().element.children.length
  await Promise.all([loadView(GemRows), loadView(SymbiontRows)])
  await flushPromises()
  expect(kept().exists()).toBe(false)
  const after = wrapper.findAll('[data-test^="gem-row-"]').length
  wrapper.unmount()
  return [before, after]
}

it("keeps the place of the rows it had last, so that nothing moves", async () => {
  const two = async () => [gemRow({ id: "a" }), gemRow({ id: "b" })]
  expect(await rowsOfGems(async () => [])).toEqual([1, 1])
  expect(await rowsOfGems(two)).toEqual([1, 2])
  expect(await rowsOfGems(two)).toEqual([2, 2])
  const many = async () => [..."abcdefgh"].map((id) => gemRow({ id }))
  await rowsOfGems(many)
  // Five of them and the line that unfolds the rest.
  expect(await rowsOfGems(many)).toEqual([6, 5])
  await rowsOfGems(two)
  const none = () => Promise.reject({ response: { status: 404 } })
  expect(await rowsOfGems(none)).toEqual([2, 0])
  expect(await rowsOfGems(none)).toEqual([0, 0])
})
