import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { expect, it, vi } from "vitest"

const auth = vi.hoisted(() => ({ mayChangeHost: true }))
const listed = { items: [], total: 0, bytes: 0, days: 12 }
vi.mock("@/platform/hosts/auth", () => ({ useAuthStore: () => auth }))
vi.mock("@/platform/api/api", () => ({ default: { get: vi.fn(async () => ({ data: listed })) } }))

import DeletedGroup from "./DeletedGroup.vue"

it.each([true, false])("lets only who may change this KT set the days (%s)", async (may) => {
  auth.mayChangeHost = may
  setActivePinia(createPinia())
  const wrapper = mount(DeletedGroup, { global: { stubs: { NumberInput: true } } })
  await flushPromises()
  expect(wrapper.find('[data-test="deleted-days"]').exists()).toBe(may)
  const said = wrapper.findAll("[data-row-status]").map((one) => one.text())
  expect(said.includes("12")).toBe(!may)
})
