import { flushPromises, mount } from "@vue/test-utils"
import { ElInputNumber, ElMessageBox, ElOption, ElSelect, ElSwitch } from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { nextTick } from "vue"

const lab = vi.hoisted(() => ({
  listBlocked: vi.fn(),
  unblockClient: vi.fn(),
  blockClient: vi.fn(async () => ({})),
  disconnectClient: vi.fn(async () => ({})),
  connectAgain: vi.fn(async () => ({})),
  takeOffList: vi.fn(async () => ({})),
  startsAtLogin: vi.fn(),
  setStartAtLogin: vi.fn(),
}))
const nodes = vi.hoisted(() => ({ labStatus: vi.fn(), list: vi.fn() }))
const graph = vi.hoisted(() => ({ snapshot: vi.fn() }))
vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  labAPI: lab,
  runtimeGraphAPI: graph,
  nodesAPI: nodes,
}))
const joining = vi.hoisted(() => ({ read: vi.fn(), change: vi.fn(), token: vi.fn() }))
vi.mock("@/features/settings/lab/joining/api", () => ({ joiningAPI: joining }))
const users = vi.hoisted(() => ({ listUsers: vi.fn() }))
vi.mock("@/features/accounts/store/authApi", () => ({ authApi: users }))

import SitesPane from "./SitesPane.vue"
import { useClusterStore } from "@/state/machines/cluster"
import { useJoiningStore } from "@/features/settings/lab/joining/joining"
import MachineMenu from "@/features/settings/lab/machines/MachineMenu.vue"
import { useAuthStore } from "@/platform/hosts/auth"
import { useDensity } from "@/platform/device/useDensity"

const SWITCH = {
  state: "closed",
  given: false,
  address: null,
  reason: "",
  detail: "",
  place: "home",
  port: 8100,
  own_address: "",
  home_address: "192.168.1.20",
  machines: 0,
  creatures: 0,
}
const OPEN = { ...SWITCH, state: "open", address: "ws://192.168.1.20:8100" }

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  lab.startsAtLogin.mockResolvedValue({ workers: {} })
  lab.listBlocked.mockResolvedValue({ blocked: [] })
  joining.read.mockResolvedValue(SWITCH)
  joining.token.mockResolvedValue("code")
  nodes.labStatus.mockRejectedValue(new Error("no server"))
})
afterEach(() => useDensity().setOverride("auto"))

const show = async () => {
  const wrapper = mount(SitesPane, {
    global: {
      components: { ElInputNumber, ElOption, ElSelect, ElSwitch },
      stubs: { ElDialog: true },
    },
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

it("asks before a machine leaves only while a creature works there, and never before a block", async () => {
  const site = (nodeId, isHost = false) => ({ nodeId, isHost, status: "online", creatures: 1 })
  useClusterStore().sites = [site("_host", true), site("gpu"), site("nas")]
  const creatures = [
    { creature_id: "a", home_node: "gpu", is_processing: true },
    { creature_id: "b", home_node: "nas" },
  ]
  graph.snapshot.mockResolvedValue({ graphs: [{ graph_id: "g", node_id: "_host", creatures }] })
  const confirm = vi.spyOn(ElMessageBox, "confirm").mockRejectedValue("cancel")
  const wrapper = await show()
  const [gpu, nas] = wrapper.findAllComponents(MachineMenu)
  const choose = async (menu, command) => {
    menu.vm.$emit("command", command)
    await flushPromises()
  }

  await choose(gpu, "disconnect")
  expect(confirm.mock.lastCall[0]).toContain("gpu")
  expect(lab.disconnectClient).not.toHaveBeenCalled()
  confirm.mockClear()
  await choose(nas, "disconnect")
  await choose(gpu, "block")
  expect(confirm).not.toHaveBeenCalled()
  expect(lab.disconnectClient.mock.calls).toEqual([["nas"]])
  expect(lab.blockClient.mock.calls[0][0]).toBe("gpu")
  confirm.mockRestore()
})

it("offers a disconnected machine back, and takes one that is away off the list", async () => {
  const status = { mode: "lab-host", clients: [{ node_id: "old", stays_off: false }] }
  const gone = [
    { node_id: "desk", last_seen: 1, sessions: ["s1"] },
    { node_id: "gone", last_seen: 1 },
  ]
  const parted = [
    { node_id: "desk", at: 1 },
    { node_id: "idle", at: 1 },
  ]
  nodes.list.mockResolvedValue({ nodes: [{ node_id: "old", status: "online" }] })
  for (const layout of ["regular", "compact"]) {
    vi.clearAllMocks()
    nodes.labStatus.mockResolvedValue({ ...status, away: gone, disconnected: parted })
    useDensity().setOverride(layout)
    await useClusterStore().hydrate()
    const wrapper = await show()
    const said = (name) => row(wrapper, name).find("[data-test='site-absent-status']").text()
    const back = (name) => row(wrapper, name).find("[data-test='site-connect-again']")
    expect([said("desk"), said("idle")].every((one) => one.startsWith("disconnected since"))).toBe(
      true,
    )
    expect(said("gone")).toMatch(/^away since/)
    expect([back("desk").exists(), back("idle").exists(), back("gone").exists()]).toEqual([
      true,
      true,
      false,
    ])
    expect(wrapper.findAllComponents(MachineMenu)[0].props()).toMatchObject({
      nodeId: "old",
      older: true,
      away: false,
    })

    await back("desk").trigger("click")
    expect(lab.connectAgain).toHaveBeenCalledWith("desk")
    nodes.labStatus.mockResolvedValue({
      ...status,
      away: gone,
      disconnected: parted,
      unlisted: ["gone", "idle"],
    })
    row(wrapper, "gone").findComponent(MachineMenu).vm.$emit("command", "remove")
    await flushPromises()
    expect(lab.takeOffList).toHaveBeenCalledWith("gone")
    expect([
      row(wrapper, "desk").exists(),
      row(wrapper, "gone").exists(),
      row(wrapper, "idle").exists(),
    ]).toEqual([true, false, false])
    wrapper.unmount()
  }
})

it("says of a machine with a newer KohakuTerrarium that this one has to be updated", async () => {
  const cluster = useClusterStore()
  cluster.away = [
    { nodeId: "left", since: null, sessions: [] },
    { nodeId: "updated", since: 1, sessions: ["s1"] },
  ]
  cluster.newer = ["updated", "never-here"]
  for (const layout of ["regular", "compact"]) {
    useDensity().setOverride(layout)
    const wrapper = await show()
    const said = (name) => row(wrapper, name).find("[data-test='site-absent-status']").text()
    expect(said("left")).toBe("away")
    for (const name of cluster.newer) expect(said(name)).toContain("Update the one here")
    wrapper.unmount()
  }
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
  const note = (name) => wrapper.find(`[data-test='login-note-${name}']`)
  expect(note("linux").text()).toContain("kt service install")
  expect(["_host", "gpu", "older", "laptop"].some((name) => note(name).exists())).toBe(false)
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

it("shows the machines on a touch screen without a table, each with its switch and what to do", async () => {
  useDensity().setOverride("compact")
  const cluster = useClusterStore()
  const site = (nodeId, isHost = false) => ({ nodeId, isHost, status: "online", creatures: 2 })
  cluster.sites = [site("_host", true), site("gpu"), site("linux"), site("older")]
  cluster.away = [{ nodeId: "laptop", since: null, sessions: ["s1"] }]
  lab.listBlocked.mockResolvedValueOnce({ blocked: ["thrown-out"] })
  lab.startsAtLogin.mockResolvedValue({
    workers: {
      gpu: { supported: true, on: false, gone: "" },
      laptop: { supported: true, on: true, gone: "" },
      linux: { supported: false, on: false, gone: "" },
    },
  })
  const wrapper = await show()
  const machine = (name) => wrapper.get(`[data-test='site-${name}']`)
  const toggle = (name) => wrapper.find(`[data-test='login-${name}']`)
  expect(wrapper.find("table").exists()).toBe(false)
  expect(machine("gpu").text()).toContain("Creatures: 2")
  expect(machine("_host").findComponent(MachineMenu).exists()).toBe(false)
  expect(machine("gpu").findComponent(MachineMenu).exists()).toBe(true)
  expect(["linux", "older"].map((name) => toggle(name).exists())).toEqual([false, false])
  expect(machine("linux").text()).toContain("kt service install")
  expect(machine("older").text()).not.toContain("login")
  expect(toggle("laptop").classes()).toContain("is-disabled")
  expect(machine("away-laptop").text()).toContain("Not connected")

  lab.setStartAtLogin.mockResolvedValueOnce({
    supported: true,
    on: true,
    gone: "C:/old/python.exe",
  })
  await toggle("gpu").find(".el-switch__core").trigger("click")
  await flushPromises()
  expect(lab.setStartAtLogin).toHaveBeenCalledWith("gpu", true)
  expect(toggle("gpu").classes()).toContain("is-checked")
  expect(machine("gpu").text().split("Its files are gone")).toHaveLength(2)

  lab.unblockClient.mockResolvedValue({})
  lab.listBlocked.mockResolvedValueOnce({ blocked: [] })
  await machine("away-thrown-out").get("[data-test='site-unblock']").trigger("click")
  await flushPromises()
  expect(lab.unblockClient).toHaveBeenCalledWith("thrown-out")
  expect(wrapper.find("[data-test='site-away-thrown-out']").exists()).toBe(false)
})

it.each([
  ["port_in_use", {}, "another program uses port 8100"],
  ["address_not_here", { own_address: "10.0.0.9" }, "10.0.0.9 is no address of this computer"],
  ["no_network", { home_address: null }, "KT opens it by itself"],
  ["failed", { detail: "something else" }, "something else"],
])("says what is in the way and what to do: %s", async (reason, more, says) => {
  joining.read.mockResolvedValue({ ...SWITCH, state: "waiting", reason, ...more })
  const wrapper = await show()
  expect(wrapper.get("[data-row-status]").text()).toContain(says)
  expect(wrapper.find("[data-control='machine.add']").exists()).toBe(false)
})

it("has no switch where the start command decides, and none for a plain account", async () => {
  joining.read.mockResolvedValue({ ...OPEN, given: true })
  const wrapper = await show()
  expect(wrapper.find("[data-control='machine.switch']").exists()).toBe(false)
  expect(wrapper.text()).toContain("--mode lab-host")
  expect(wrapper.find("[data-control='machine.add']").exists()).toBe(true)
  wrapper.unmount()

  vi.spyOn(useAuthStore(), "mayChangeHost", "get").mockReturnValue(false)
  joining.read.mockClear()
  expect((await show()).find("[data-test='join-switch']").exists()).toBe(false)
  expect(joining.read).not.toHaveBeenCalled()
})

it("warns beside the home network until the address of the user is encrypted", async () => {
  joining.read.mockResolvedValue(OPEN)
  const wrapper = await show()
  const warning = () => wrapper.find("[data-test='join-unencrypted']").exists()
  expect(warning()).toBe(true)
  joining.change.mockResolvedValue({ ...OPEN, own_address: "wss://kt.example" })
  await useJoiningStore().change({ address: "wss://kt.example" })
  await flushPromises()
  expect(warning()).toBe(false)
})

it("writes the command with the pass code, and forgets that when nobody may join", async () => {
  joining.read.mockResolvedValue(OPEN)
  await show()
  const store = useJoiningStore()
  expect(store.command()).toBe("kt client --host ws://192.168.1.20:8100 --token=code")
  expect(store.command({ name: "attic", atLogin: true })).toBe(
    "kt service install --client --name attic --host-url ws://192.168.1.20:8100 --host-token=code",
  )
  joining.change.mockResolvedValue(SWITCH)
  await store.change({ on: false })
  expect(store.command()).toBe("")
})

it("is free for the next change while the machines are still asked for", async () => {
  const wrapper = await show()
  nodes.labStatus.mockReturnValue(new Promise(() => {}))
  joining.token.mockReturnValue(new Promise(() => {}))
  joining.change.mockResolvedValue({ ...SWITCH, state: "waiting", reason: "port_in_use" })
  await wrapper.get("[data-test='join-more']").trigger("click")
  const port = () => wrapper.findComponent(ElInputNumber)
  void useJoiningStore().change({ on: true })
  await nextTick()
  expect(port().props("disabled")).toBe(true)
  await flushPromises()
  expect(port().props("disabled")).toBe(false)
})

it("lets an administrator have the command for the machine of somebody else", async () => {
  const auth = useAuthStore()
  joining.read.mockResolvedValue(OPEN)
  joining.token.mockImplementation(async (account) => (account ? `code-${account}` : "code"))
  users.listUsers.mockResolvedValue([
    { id: 1, username: "ada", is_active: true },
    { id: 2, username: "mira", is_active: true },
    { id: 3, username: "left", is_active: false },
  ])
  const wrapper = await show()
  const choice = () => wrapper.findComponent(ElSelect)
  expect(choice().exists()).toBe(false)
  // The page is often there before it knows who is logged in.
  auth.capabilitiesByHost = { _same_origin: { multi_user: { enabled: true } } }
  auth.sameOriginUser = { id: 1, username: "ada", role: "admin" }
  await flushPromises()
  const offered = wrapper.findAllComponents(ElOption).map((one) => one.props("label"))
  expect(offered).toEqual(["ada", "mira"])
  choice().vm.$emit("change", 2)
  await flushPromises()
  expect(useJoiningStore().command()).toContain("--token=code-2")
})

it("says that the clock of a machine is wrong, not that it is a few seconds off", async () => {
  const cluster = useClusterStore()
  const site = (nodeId) => ({ nodeId, isHost: false, status: "online", creatures: 0 })
  cluster.sites = [site("desk"), site("attic"), site("barn")]
  cluster.clocks = { desk: 185, attic: -7200, barn: 30 }
  for (const density of ["regular", "compact"]) {
    useDensity().setOverride(density)
    const wrapper = await show()
    const notes = wrapper.findAll("[data-test^='clock-note-']").map((one) => one.text())
    expect(notes).toHaveLength(2)
    expect(notes[0]).toContain("3 minutes ahead")
    expect(notes[1]).toContain("2 hours behind")
    wrapper.unmount()
  }
})

it("says beside a machine that left with the former address of this computer what to do", async () => {
  // Changed twice within a minute: a machine that left then never knew the one between.
  const former_addresses = [
    { address: "ws://192.168.1.7:8100", until: 1000 },
    { address: "ws://127.0.0.1:8100", until: 1020 },
  ]
  joining.read.mockResolvedValue({ ...OPEN, former_addresses })
  useClusterStore().away = [
    { nodeId: "quarry", since: 1_005_000, sessions: [] },
    // Was here at the address of now.
    { nodeId: "later", since: 5_000_000, sessions: [] },
  ]
  for (const layout of ["regular", "compact"]) {
    useDensity().setOverride(layout)
    const wrapper = await show()
    const notes = wrapper.findAll("[data-test^='address-note-']")
    expect(notes.map((one) => one.attributes("data-test"))).toEqual(["address-note-quarry"])
    expect(notes[0].text()).toContain("192.168.1.7")
    wrapper.unmount()
  }
})
