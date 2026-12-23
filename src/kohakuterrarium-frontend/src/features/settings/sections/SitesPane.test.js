import { flushPromises, mount } from "@vue/test-utils"
import { ElSwitch } from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const lab = vi.hoisted(() => ({
  listBlocked: vi.fn(),
  unblockClient: vi.fn(),
  startsAtLogin: vi.fn(),
  setStartAtLogin: vi.fn(),
}))
vi.mock("@/platform/api/api", async (original) => ({ ...(await original()), labAPI: lab }))

import SitesPane from "./SitesPane.vue"
import { useClusterStore } from "@/features/cluster/store/cluster"

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  lab.startsAtLogin.mockResolvedValue({ workers: {} })
})

const show = async () => {
  const wrapper = mount(SitesPane, {
    global: { components: { ElSwitch }, stubs: { SpawnClientWizard: true } },
  })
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

it("switches the start at login of a connected machine, and shows that of one that is away", async () => {
  const cluster = useClusterStore()
  const site = (nodeId, isHost = false) => ({ nodeId, isHost, status: "online", creatures: 0 })
  cluster.sites = [site("_host", true), site("gpu"), site("linux"), site("older")]
  cluster.away = [{ nodeId: "laptop", since: null, sessions: [] }]
  lab.listBlocked.mockResolvedValue({ blocked: [] })
  const said = (on, more) => ({ supported: true, on, gone: "", ...more })
  lab.startsAtLogin.mockResolvedValue({
    workers: {
      gpu: said(false),
      laptop: said(true),
      linux: { supported: false, on: false, gone: "" },
    },
  })
  const wrapper = await show()
  const toggle = (name) => wrapper.find(`[data-test='login-${name}']`)
  const isOn = (name) => toggle(name).classes().includes("is-checked")
  expect(["_host", "linux", "older"].map((name) => toggle(name).exists())).toEqual([
    false,
    false,
    false,
  ])
  expect([isOn("gpu"), isOn("laptop")]).toEqual([false, true])
  expect(toggle("laptop").classes()).toContain("is-disabled")

  lab.setStartAtLogin.mockResolvedValueOnce(said(true, { gone: "C:/old/python.exe" }))
  await toggle("gpu").find(".el-switch__core").trigger("click")
  await flushPromises()
  expect(lab.setStartAtLogin).toHaveBeenCalledWith("gpu", true)
  expect(isOn("gpu")).toBe(true)
  expect(wrapper.find("[title='C:/old/python.exe']").exists()).toBe(true)

  lab.setStartAtLogin.mockRejectedValueOnce(new Error("too long"))
  await toggle("gpu").find(".el-switch__core").trigger("click")
  await flushPromises()
  expect(isOn("gpu")).toBe(true)
})
