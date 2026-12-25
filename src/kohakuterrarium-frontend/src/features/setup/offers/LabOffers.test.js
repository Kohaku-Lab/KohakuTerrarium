/** The recommended packages on the Lab page: until they are taken or put away. */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

import { offer, ownerView } from "@/features/setup/testing"

const api = vi.hoisted(() => ({ offers: vi.fn(), take: vi.fn(), putAway: vi.fn(async () => {}) }))
vi.mock("@/state/setup/setupApi", () => ({ setupAPI: api }))
vi.mock("@/state/audit/audit", () => ({
  useAuditStore: () => ({ accept: async () => {} }),
}))
const changes = vi.hoisted(() => [])
vi.mock("@/platform/ws/serverChanges/useServerChanged", () => ({
  useServerChanged: (_what, run) => changes.push(run),
}))

import LabOffers from "./LabOffers.vue"
import { setup } from "@/state/setup/state"
import { useTabsStore } from "@/state/tabs/tabs"

const names = (lab) =>
  lab
    .findAll('[data-test^="offer-look-"], [data-test^="offer-take-"]')
    .map((button) => button.attributes("data-test"))

beforeEach(() => {
  setActivePinia(createPinia())
  changes.length = 0
  setup.view = ownerView({ needed: false, fresh: false, connected: true })
  const claude = offer("kt-claude-code", { kind: "program", program: "claude-code" })
  api.offers.mockResolvedValue({ offers: [offer("kt-biome"), claude] })
})

it("keeps an installed one to say so, and forgets one that was put away", async () => {
  const lab = mount(LabOffers)
  await flushPromises()
  expect(names(lab)).toEqual(["offer-take-kt-biome", "offer-take-kt-claude-code"])

  api.take.mockResolvedValue({ offer: offer("kt-biome", { state: "installed" }), problem: null })
  await lab.find('[data-test="offer-take-kt-biome"]').trigger("click")
  await flushPromises()
  api.offers.mockResolvedValue({ offers: [offer("kt-claude-code", { kind: "program" })] })
  await changes[0]()
  await flushPromises()
  expect(names(lab)).toEqual(["offer-look-kt-biome", "offer-take-kt-claude-code"])

  for (const name of ["kt-biome", "kt-claude-code"]) {
    await lab.find(`[data-test="offer-away-${name}"]`).trigger("click")
    await flushPromises()
  }
  expect(api.putAway.mock.calls).toEqual([["kt-claude-code"]])
  expect(lab.find('[data-test="lab-offers"]').exists()).toBe(false)
})

it("leads from a program to the one place where it is connected", async () => {
  const lab = mount(LabOffers)
  await flushPromises()
  await lab.find('[data-test="offer-take-kt-claude-code"]').trigger("click")
  expect(useTabsStore().byId.symbiont).toMatchObject({ start: "creature", program: "claude-code" })
})

it("waits until the first run is over", async () => {
  setup.view = ownerView()
  const lab = mount(LabOffers)
  await flushPromises()
  expect(lab.find('[data-test="lab-offers"]').exists()).toBe(false)
})
