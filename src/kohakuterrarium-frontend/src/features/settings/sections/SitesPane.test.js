import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const lab = vi.hoisted(() => ({ listBlocked: vi.fn(), unblockClient: vi.fn() }))
vi.mock("@/platform/api/api", async (original) => ({ ...(await original()), labAPI: lab }))

import SitesPane from "./SitesPane.vue"
import { useClusterStore } from "@/features/cluster/store/cluster"

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
})

const show = async () => {
  const wrapper = mount(SitesPane, { global: { stubs: { SpawnClientWizard: true } } })
  await flushPromises()
  return wrapper
}
const row = (wrapper, name) => wrapper.find(`[data-test='site-away-${name}']`)

it("shows each blocked machine once, and unblocks it", async () => {
  useClusterStore().away = [
    { nodeId: "left", since: null, sessions: [] },
    { nodeId: "thrown-out", since: null, sessions: ["s1"] },
  ]
  lab.listBlocked.mockResolvedValueOnce({ blocked: ["thrown-out", "from-before"] })
  const wrapper = await show()
  expect(wrapper.findAll("[data-test^='site-away-']")).toHaveLength(3)
  expect(row(wrapper, "left").find("[data-test='site-unblock']").exists()).toBe(false)
  for (const name of ["thrown-out", "from-before"])
    expect(row(wrapper, name).find("[data-test='site-absent-status']").text()).toBe("Blocked")

  lab.unblockClient.mockResolvedValue({})
  lab.listBlocked.mockResolvedValueOnce({ blocked: ["thrown-out"] })
  await row(wrapper, "from-before").find("[data-test='site-unblock']").trigger("click")
  await flushPromises()
  expect(lab.unblockClient).toHaveBeenCalledWith("from-before")
  expect(row(wrapper, "from-before").exists()).toBe(false)
  expect(row(wrapper, "thrown-out").exists()).toBe(true)
})

it("shows the machines where no list can be read", async () => {
  useClusterStore().away = [{ nodeId: "left", since: null, sessions: [] }]
  lab.listBlocked.mockRejectedValue(new Error("404"))
  expect(row(await show(), "left").exists()).toBe(true)
})
