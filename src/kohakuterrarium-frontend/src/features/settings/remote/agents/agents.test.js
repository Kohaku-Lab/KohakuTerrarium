/** The part for agents, over a server that keeps what the page does. */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

const server = vi.hoisted(() => ({ status: null, asked: [], url: "https://a.example/agents/mcp" }))

vi.mock("@/state/remote/api", () => {
  const agents = (change) =>
    (server.status = { ...server.status, agents: { ...server.status.agents, ...change } })
  const act =
    (name, does) =>
    async (...args) => {
      server.asked.push([name, ...args])
      does?.(...args)
      return server.status
    }
  const without = (list, id) => server.status.agents[list].filter((one) => one.id !== id)
  return {
    remoteAccessAPI: {
      self: async () => ({ can_manage: true, at_computer: true, device: null }),
      status: async () => server.status,
      download: act("download"),
      setUp: act("setUp"),
    },
    remoteAgentsAPI: {
      addFolder: act("addFolder", (path) => agents({ folders: [{ id: "f1", path, there: true }] })),
      removeFolder: act("removeFolder", () => agents({ folders: [] })),
      open: act("open", (way) =>
        agents({ state: "open", way, address: server.url, seconds_expected: 900 }),
      ),
      close: act("close", (way) => {
        const openings = server.status.agents.openings?.filter((one) => one.way !== way)
        agents(openings?.length ? { openings } : { state: "closed", address: null, openings })
      }),
      expect: act("expect"),
      answer: act("answer", (id) => agents({ requests: without("requests", id) })),
      change: act("change"),
      remove: act("remove", (id) => agents({ agents: without("agents", id) })),
      addKey: async (name, way) => {
        server.asked.push(["addKey", name, way])
        return { id: "k1", address: `${server.url}/secret` }
      },
      address: async () => `${server.url}/secret`,
    },
  }
})
vi.mock("@/platform/ws/serverChanges/poller", () => ({
  createChangePoller: (_kind, callback) => ({ start: callback, stop: () => {} }),
}))
vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  projectsAPI: {
    list: async () => ({
      projects: [
        { path: "C:\\work\\site", name: "site", node: "_host", exists: true },
        { path: "/srv/far", name: "far", node: "attic", exists: null },
      ],
    }),
  },
}))
vi.mock("element-plus", async (original) => ({
  ...(await original()),
  ElMessageBox: { confirm: vi.fn(async () => true) },
}))

import DeviceRequest from "@/features/settings/remote/DeviceRequest.vue"
import RemoteSection from "@/features/settings/remote/RemoteSection.vue"
import { useRemoteAccessStore } from "@/state/remote/remoteAccess"

const WAYS = [
  { id: "home", serves: ["devices"], missing: null },
  { id: "cloudflare_quick", serves: ["devices", "agents"], missing: null },
  {
    id: "ngrok",
    serves: ["devices", "agents"],
    missing: "setup_needed",
    fixed: true,
    setup: { step: "key" },
  },
  {
    id: "openai",
    serves: ["agents"],
    missing: "setup_needed",
    fixed: true,
    setup: { step: "tunnel" },
  },
]
const NOTHING = {
  state: "closed",
  way: null,
  address: null,
  reason: null,
  seconds_expected: 0,
  requests: [],
  agents: [],
  folders: [],
  has_screen: false,
}
const CHATGPT = {
  id: "a1",
  name: "ChatGPT",
  added_at: 1,
  used_at: 2,
  has_key: false,
  screen: false,
  manages: false,
  calls: [{ at: 1, tool: "bash", about: "npm test" }],
}
const REQUEST = { id: "r1", number: "4821", name: "ChatGPT", host: "chatgpt.com" }

const stubs = {
  "el-input": {
    props: ["modelValue"],
    emits: ["update:modelValue"],
    template:
      '<input :value="modelValue" @input="$emit(`update:modelValue`, $event.target.value)" />',
  },
  "el-switch": {
    emits: ["change"],
    template: '<button @click="$emit(`change`, true)" />',
  },
  "el-dialog": {
    props: ["title", "beforeClose"],
    template:
      '<div><h1>{{ title }}</h1><button data-action="close-window" @click="beforeClose()" /><slot /><slot name="footer" /></div>',
  },
}
let mounted = []

async function show(component) {
  const wrapper = mount(component, { global: { stubs } })
  mounted.push(wrapper)
  await flushPromises()
  return wrapper
}

const agentsPart = async () => {
  const section = await show(RemoteSection)
  await section.get('[data-part="agents"]').trigger("click")
  await flushPromises()
  return section
}
const press = async (wrapper, selector) => {
  await wrapper.get(selector).trigger("click")
  await vi.dynamicImportSettled()
  await flushPromises()
}
const now = (agents) =>
  (server.status = { ...server.status, agents: { ...server.status.agents, ...agents } })

beforeEach(async () => {
  setActivePinia(createPinia())
  server.asked = []
  server.status = {
    state: "closed",
    devices: [],
    request: null,
    ways: WAYS,
    pages: { offered: false },
    public: { offered: false },
    agents: NOTHING,
  }
  useRemoteAccessStore().start()
  await flushPromises()
})

afterEach(() => {
  mounted.forEach((wrapper) => wrapper.unmount())
  mounted = []
})

it("goes from nothing to an address with a folder, a way and Open", async () => {
  const part = await agentsPart()
  const open = part.get('[data-action="open-agents"]')
  expect(open.attributes("disabled")).toBeDefined()
  // A folder on another machine and the home network are not for agents.
  expect(part.findAll("[data-folder]").map((one) => one.attributes("data-folder"))).toEqual([
    "C:\\work\\site",
  ])
  expect(part.find('[data-agents-way="home"]').exists()).toBe(false)

  await press(part, "[data-folder]")
  await press(part, '[data-agents-way="ngrok"] button')
  expect(open.attributes("disabled")).toBeDefined()
  await press(part, '[data-agents-way="cloudflare_quick"] button')
  await press(part, '[data-action="open-agents"]')
  expect(server.asked).toEqual([
    ["addFolder", "C:\\work\\site"],
    ["open", "cloudflare_quick"],
  ])
  expect(part.text()).toContain(server.url)
  expect(part.get('[data-test="add-agent"]').text()).toContain("chatgpt.com/plugins")

  await press(part, '[data-client="other"]')
  await part.get('[data-test="add-agent"] input').setValue("Cursor")
  await part.get('[data-test="add-agent"] form').trigger("submit")
  await flushPromises()
  expect(server.asked.at(-1)).toEqual(["addKey", "Cursor", "cloudflare_quick"])
  expect(part.get('[data-test="key-address"]').text()).toContain(`${server.url}/secret`)

  // Nobody can use an address, or copy it, before it leads here.
  now({ state: "opening", way: "cloudflare_quick", address: server.url })
  await useRemoteAccessStore().refresh()
  await flushPromises()
  expect(part.text()).not.toContain(server.url)
})

it("says which program is missing, fetches it, and opens when it is there", async () => {
  const quick = {
    id: "cloudflare_quick",
    serves: ["devices", "agents"],
    missing: "program_missing",
    download: { name: "cloudflared", source: "x", size: 5e7, done: null, reason: null },
  }
  server.status = {
    ...server.status,
    ways: [quick],
    agents: { ...NOTHING, folders: [{ id: "f1", path: "/a", there: true }] },
  }
  await useRemoteAccessStore().refresh()
  const part = await agentsPart()
  await press(part, '[data-agents-way="cloudflare_quick"] button')
  expect(part.get("[data-agents-hint]").text()).toContain("50 MB")
  await press(part, '[data-action="open-agents"]')
  expect(server.asked).toEqual([["download", "cloudflare_quick"]])
  server.status = { ...server.status, ways: [{ ...quick, missing: null, download: null }] }
  await useRemoteAccessStore().refresh()
  await flushPromises()
  expect(server.asked.at(-1)).toEqual(["open", "cloudflare_quick"])
})

it("has several addresses side by side, and the steps are for the chosen one", async () => {
  const own = "https://kt.example/agents/mcp"
  const one = (way, address) => ({ way, address, state: "open", reason: null })
  now({
    state: "open",
    way: "cloudflare_quick",
    address: server.url,
    openings: [one("cloudflare_quick", server.url), one("ngrok", own)],
    folders: [{ id: "f1", path: "/a", there: true }],
  })
  await useRemoteAccessStore().refresh()
  const part = await agentsPart()
  const shown = () =>
    part.findAll('[data-test="agents-address"]').map((one) => one.attributes("data-address-of"))
  expect(shown()).toEqual(["cloudflare_quick", "ngrok"])
  await press(part, '[data-client="other"]')
  const steps = part.get('[data-test="add-agent"]')
  expect(steps.text()).toContain(`kt ${server.url}`)
  expect(steps.get("[data-chosen-address]").text()).toContain(server.url)
  await press(steps, '[data-address-way="ngrok"]')
  expect(steps.get("[data-chosen-address]").text()).toContain(own)
  expect(steps.text()).toContain(`kt ${own}`)
  await steps.get("form").trigger("submit")
  await flushPromises()
  expect(server.asked.at(-1)).toEqual(["addKey", "", "ngrok"])

  // Whatever is still closed can be opened beside them.
  await press(part, "[data-settings-fold]")
  const closed = part.findAll("[data-agents-way]").map((one) => one.attributes("data-agents-way"))
  expect(closed).toEqual(["openai"])
  await press(part, '[data-address-of="ngrok"] [data-action="close-agents"]')
  expect(server.asked.at(-1)).toEqual(["close", "ngrok"])
  expect(shown()).toEqual(["cloudflare_quick"])
})

it("asks about an agent by itself only while one is expected", async () => {
  now({ state: "open", way: "ngrok", address: server.url, requests: [REQUEST] })
  await useRemoteAccessStore().refresh()
  const dialog = await show(DeviceRequest)
  await vi.dynamicImportSettled()
  await flushPromises()
  expect(dialog.find("[data-number]").exists()).toBe(false)

  const part = await agentsPart()
  await press(part, '[data-action="answer-agent"]')
  expect(dialog.get("[data-number]").text()).toBe("4821")
  expect(dialog.text()).toContain("chatgpt.com")
  await press(dialog, '[data-action="close-window"]')
  expect(dialog.find("[data-number]").exists()).toBe(false)

  now({ seconds_expected: 60, requests: [{ ...REQUEST, id: "r2", number: "1111" }] })
  await useRemoteAccessStore().refresh()
  await flushPromises()
  expect(dialog.get("[data-number]").text()).toBe("1111")
  await press(dialog, '[data-action="allow"]')
  expect(server.asked).toEqual([["answer", "r2", true]])
  expect(dialog.find("[data-number]").exists()).toBe(false)
})

it("shows what an agent did, gives it more, and shuts it out", async () => {
  now({
    state: "open",
    way: "ngrok",
    address: server.url,
    agents: [CHATGPT, { ...CHATGPT, id: "k1", name: "Cursor", has_key: true, calls: [] }],
  })
  await useRemoteAccessStore().refresh()
  const part = await agentsPart()
  const row = part.get('[data-agent="a1"]')
  expect(row.text()).toContain("bash · npm test")
  await press(row, '[data-action="agent-more"]')
  await press(row, '[data-switch="manage"]')
  expect(server.asked.at(-1)).toEqual(["change", "a1", { manage: true }])

  const other = part.get('[data-agent="k1"]')
  await press(other, '[data-action="agent-more"]')
  expect(other.text()).not.toContain("/secret")
  await press(other, '[data-action="show-address"]')
  expect(other.text()).toContain(`${server.url}/secret`)

  await press(row, '[data-action="remove-agent"]')
  expect(part.find('[data-agent="a1"]').exists()).toBe(false)
  expect(part.find('[data-agent="k1"]').exists()).toBe(true)
})

it("leads ChatGPT through OpenAI's tunnel, where nobody signs in", async () => {
  now({ folders: [{ id: "f1", path: "/a", there: true }] })
  await useRemoteAccessStore().refresh()
  const devices = await show(RemoteSection)
  expect(devices.find('[data-way="openai"]').exists()).toBe(false)
  expect(devices.find('[data-way="home"]').exists()).toBe(true)

  const part = await agentsPart()
  await press(part, '[data-agents-way="openai"] button')
  const save = part.get('[data-setup="tunnel"] [data-action="setup"]')
  await part.get('[data-field="name"]').setValue("tunnel_1")
  expect(save.attributes("disabled")).toBeDefined()
  await part.get('[data-field="key"]').setValue("sk-1")
  await part.get('[data-field="program"]').setValue("/x/tunnel-client")
  await part.get('[data-setup="tunnel"]').trigger("submit")
  await flushPromises()
  const typed = { name: "tunnel_1", key: "sk-1", program: "/x/tunnel-client" }
  expect(server.asked).toEqual([["setUp", "openai", typed]])

  const openai = { ...WAYS.at(-1), missing: null, setup: null }
  server.status = { ...server.status, ways: [openai] }
  const newOne = { ...CHATGPT, used_at: 1, calls: [] }
  now({ state: "open", way: "openai", address: "tunnel_1", agents: [newOne] })
  await useRemoteAccessStore().refresh()
  await flushPromises()
  expect(part.get('[data-test="agents-address"]').text()).toContain("tunnel_1")
  expect(part.get('[data-agent="a1"]').text()).toContain("Has not been here yet")
  const steps = part.get('[data-test="add-agent"]')
  expect(steps.text()).toContain("Tunnel")
  expect(steps.text()).not.toContain("OAuth")
  // An address with a key would lead nowhere.
  expect(steps.find('[data-client="other"]').exists()).toBe(false)

  // Another program can take the same tunnel; it is named only while it does.
  expect(part.find("[data-shared-address]").exists()).toBe(false)
  const shared = { ...openai, stop_other: "kt mcp-serve stop --home-dir X" }
  server.status = { ...server.status, ways: [shared] }
  await useRemoteAccessStore().refresh()
  await flushPromises()
  const said = part.get('[data-test="agents-address"] [data-shared-address]').text()
  expect(said).toContain("kt mcp-serve stop --home-dir X")
})
