import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { h, ref } from "vue"

import MadeSection from "@/features/studio/design/creature/MadeSection.vue"
import WhoSection from "@/features/studio/design/creature/WhoSection.vue"
import PartPage from "@/features/studio/design/part/PartPage.vue"
import PartSettings from "@/features/studio/design/part/PartSettings.vue"
import ServerPart from "@/features/studio/design/part/ServerPart.vue"
import { provideDesign } from "@/features/studio/design/useDesign"
import { takePart } from "@/features/studio/raise/openPart"
import { creatureAPI, raiseAPI, validateAPI } from "@/features/studio/store/api"
import { useStudioCreatureStore } from "@/features/studio/store/creature"
import { openStudioWith } from "@/state/tabs/studioDoor"

const FILE = "prompts/system.md"
/** The server: the creature as its files have it, and as the keeper found and left it. */
const disk = { now: null, before: null, left: null }
const copy = (value) => JSON.parse(JSON.stringify(value))
const read = () => copy({ name: "post", path: "/w/post", effective: {}, ...disk.now })

let wrapper, raised
beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  const config = { name: "post", system_prompt_file: FILE, tools: ["read"] }
  disk.before = { id: "1", config, prompts: { [FILE]: "You read." }, files: {} }
  disk.left = {
    config: { ...config, tools: ["read", "write"] },
    prompts: { [FILE]: "You read.\nYou answer." },
  }
  disk.now = copy(disk.left)
  vi.spyOn(raiseAPI, "before").mockImplementation(async () => copy(disk.before))
  vi.spyOn(raiseAPI, "generations").mockImplementation(async () => ({
    generations: [{ id: "2", by: "keeper" }],
  }))
  vi.spyOn(raiseAPI, "changes").mockImplementation(async () => ({
    before: copy(disk.before),
    now: copy(disk.left),
    files: {},
  }))
  vi.spyOn(raiseAPI, "skills").mockResolvedValue([])
  vi.spyOn(raiseAPI, "show").mockResolvedValue()
  vi.spyOn(validateAPI, "creature").mockResolvedValue({ ok: true })
  vi.spyOn(creatureAPI, "load").mockImplementation(async () => read())
  vi.spyOn(creatureAPI, "save").mockImplementation(async (_name, { config, prompts }) => {
    disk.now = {
      config: { ...disk.now.config, ...config },
      prompts: { ...disk.now.prompts, ...prompts },
    }
    return read()
  })
})
afterEach(() => {
  wrapper?.unmount()
  vi.useRealTimers()
})

/** The page of the creature with `parts(design)` on it. */
async function open(parts, stubs = {}) {
  const creature = useStudioCreatureStore()
  await creature.load("post")
  raised = {
    state: ref({ before: "1", keeper: { busy: false }, trial: {} }),
    save: async () => !!(await creature.save())?.ok,
    tellKeeper() {},
    title: ref("post"),
  }
  const Page = {
    setup() {
      const design = provideDesign({ name: () => "post", raised })
      return () => parts(design)
    },
  }
  wrapper = mount(Page, { global: { stubs } })
  await flushPromises()
  return creature
}
const made = () => wrapper.get("[data-test=design-made]")
const who = () => wrapper.get("[data-test=design-who]")
const marked = (section) => section.find("[data-test=design-changed]").exists()

it("marks what the keeper changed, and takes back one piece while the user's own words stay", async () => {
  const creature = await open(() => [h(WhoSection), h(MadeSection)])
  expect([marked(who()), marked(made())]).toEqual([true, true])
  creature.setPromptFile(FILE, "You read.\nYou answer.\nBriefly.")
  await creature.save()
  await flushPromises()
  expect(marked(who())).toBe(true)

  await who().get("[data-test=design-take-back]").trigger("click")
  await flushPromises()
  expect(disk.now.prompts[FILE]).toBe("You read.\nBriefly.")
  expect(disk.now.config.tools.map((one) => one.name || one)).toEqual(["read", "write"])
  expect([marked(who()), marked(made())]).toEqual([false, true])
})

it("shows the marks of the last look when an earlier one is answered after it", async () => {
  const creature = await open(() => [h(WhoSection), h(MadeSection)])
  let answer
  raiseAPI.before.mockImplementationOnce(() => new Promise((done) => (answer = done)))
  raised.state.value = { ...raised.state.value, before: "2" }
  await flushPromises()
  raised.state.value = { ...raised.state.value, before: "1" }
  await flushPromises()
  answer({ ...copy(disk.left), id: "2", files: {} })
  await flushPromises()
  expect(creature.name).toBe("post")
  expect([marked(who()), marked(made())]).toEqual([true, true])
})

it("edits the options a plugin declares: a list by its entries, objects as JSON, and leaves out emptied ones", async () => {
  const schema = {
    days: { type: "list", item_type: "int", default: [], label: "Closed on" },
    profiles: { type: "list", item_type: "dict", default: [], doc: "Rules" },
    limits: { type: "dict", default: null },
  }
  const options = { params: [], schema }
  disk.now.config.plugins = [{ name: "rules", options: { limits: { soft: 3 }, days: [2] } }]
  const creature = await open(({ made }) =>
    made.value.plugins.map((row) => h(PartSettings, { kind: "plugin", row, options })),
  )
  const field = (key) => wrapper.get(`[data-field="${key}"]`)
  expect(field("days").text()).toContain("Closed on")
  expect(JSON.parse(field("limits").get("textarea").element.value)).toEqual({ soft: 3 })
  await field("profiles").get("textarea").setValue('[{"name": "one"}]')
  await field("limits").get("textarea").setValue("")
  await field("days").get("[data-test=value-new]").setValue("6")
  await field("days").get("[data-test=value-add]").trigger("click")
  await field("days").get("[data-test=value-remove]").trigger("click")
  expect(creature.config.plugins[0].options).toEqual({ profiles: [{ name: "one" }], days: [6] })
})

it("tells what a part is for, and offers a sentence only for a part that has none and is its own", async () => {
  disk.now.config.plugins = ["quiet", "closed"].map((name) => ({
    name,
    type: "custom",
    module: `./plugins/${name}.py`,
  }))
  disk.now.effective = {
    plugins: ["quiet", "closed"],
    own_plugins: [
      { name: "quiet", description: "" },
      { name: "closed", description: "Reminds it of closed days. Always." },
    ],
  }
  await open(() => [h(MadeSection)])
  const card = (name) => wrapper.get(`[data-test=design-part-${name}]`)
  expect(card("closed").text()).toContain("Reminds it of closed days.")
  expect(card("closed").find(".st-link").exists()).toBe(false)
  expect(card("quiet").find(".st-link").exists()).toBe(true)
})

it.each([
  ["streamable_http", "streamable_http"],
  ["Streamable-HTTP", "streamable_http"],
  ["http", "sse"],
  ["sse", "sse"],
  ["stdio", "stdio"],
])(
  "shows the transport %s of an MCP server as %s, and changes nothing by itself",
  async (transport, shown) => {
    const server = { name: "mail", transport, url: "https://example.org/mcp" }
    disk.now.config.mcp_servers = [server]
    const creature = await open(({ made }) =>
      made.value.tools.filter((row) => row.kind === "servers").map((row) => h(ServerPart, { row })),
    )
    const select = wrapper.get("select")
    expect(select.element.value).toBe(shown)
    expect(creature.dirty).toBe(false)
    const other = shown === "sse" ? "streamable_http" : "sse"
    await select.setValue(other)
    expect(creature.mcpServers).toEqual([{ ...server, transport: other }])
  },
)

const SWITCH = {
  props: ["modelValue"],
  emits: ["change"],
  template: `<button @click="$emit('change', !modelValue)">{{ modelValue ? "on" : "off" }}</button>`,
}

it("leaves out a server that every creature has, by a line in its config that goes again", async () => {
  disk.now.effective = { mcp_servers: ["mail", "maps"], mcp_off: ["maps"] }
  const page = ({ made }) =>
    made.value.tools.filter((row) => row.kind === "servers").map((row) => h(ServerPart, { row }))
  const creature = await open(page, { ElSwitch: SWITCH })
  const switches = () => wrapper.findAll("[data-test=design-server-on]")
  const shown = () => switches().map((one) => one.text())
  expect(shown()).toEqual(["on", "off"])
  await switches()[0].trigger("click")
  expect(creature.mcpServers).toEqual([{ name: "mail", enabled: false }])
  expect(shown()).toEqual(["off", "off"])
  await switches()[1].trigger("click")
  expect(shown()).toEqual(["off", "on"])
  await switches()[0].trigger("click")
  expect(creature.mcpServers).toEqual([{ name: "maps", enabled: true }])
  expect(shown()).toEqual(["on", "on"])
})

it("shows a part that nobody has any more as gone, and takes it out", async () => {
  disk.now.config.subagents = ["worker", "critic"]
  const message = "no builtin sub-agent named 'worker'"
  disk.now.effective = {
    subagents: ["worker", "critic"],
    gone: { subagents: { worker: { message, said: {} } } },
  }
  const creature = await open(({ part }) => [
    h(MadeSection),
    part.value && h(PartPage, { key: part.value.name, row: part.value }),
  ])
  const gone = () => wrapper.findAll("[data-test^=design-gone-]")
  expect(gone().map((one) => one.attributes("data-test"))).toEqual(["design-gone-worker"])
  await wrapper.get("[data-test=design-part-worker]").trigger("click")
  expect(wrapper.get("[data-test=design-part-gone]").text()).toContain(message)
  await wrapper.get("[data-test=design-part-remove]").trigger("click")
  await creature.save()
  await flushPromises()
  expect(disk.now.config.subagents.map((one) => one.name)).toEqual(["critic"])
  expect(gone()).toHaveLength(0)
})

it("opens a gone part of the creature it is built on over there", async () => {
  const base = "@garden/creatures/gardener"
  disk.now.effective = {
    subagents: ["worker"],
    gone: { subagents: { worker: { message: "no worker", said: {}, base } } },
  }
  const opened = []
  openStudioWith({ openCreature: async (place) => opened.push(place) })
  const creature = await open(({ part }) => [
    h(MadeSection),
    part.value && h(PartPage, { key: part.value.name, row: part.value }),
  ])
  await wrapper.get("[data-test=design-part-worker]").trigger("click")
  expect(wrapper.find("[data-test=design-part-remove]").exists()).toBe(false)
  expect(wrapper.get("[data-test=design-part-gone]").text()).toContain("@garden/gardener")
  creature.patch("description", "Reads letters.")
  await wrapper.get("[data-test=design-part-base]").trigger("click")
  await flushPromises()
  expect(opened).toEqual([{ workspace: "@garden", name: "gardener" }])
  expect(takePart("gardener")).toBe("subagents:worker")
  expect(disk.now.config.description).toBe("Reads letters.")
})
