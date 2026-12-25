import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { creatureAPI, raiseAPI, validateAPI } from "@/features/studio/store/api"
import { useStudioCreatureStore } from "@/features/studio/store/creature"

import PartsAside from "./PartsAside.vue"

const FILE = "prompts/system.md"
/** The server: the creature as its files have it, and as the keeper found it. */
const disk = { now: null, before: null }
const read = () =>
  JSON.parse(JSON.stringify({ name: "post", path: "/w/post", effective: {}, ...disk.now }))

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  const config = {
    name: "post",
    description: "Reads mail",
    system_prompt_file: FILE,
    tools: ["read"],
  }
  disk.before = { id: "1", config, prompts: { [FILE]: "You read." }, files: {} }
  disk.now = {
    config: { ...config, description: "Reads letters", tools: ["read", "write"] },
    prompts: { [FILE]: "You read." },
  }
  vi.spyOn(raiseAPI, "before").mockImplementation(async () => disk.before)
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

async function open() {
  const store = useStudioCreatureStore()
  await store.load("post")
  const save = async () => !!(await store.save())?.ok
  const w = mount(PartsAside, { props: { beforeId: "1", save }, attachTo: document.body })
  await flushPromises()
  return { w, store }
}
const marked = (w) =>
  w
    .findAll("[data-test^='raise-change-']")
    .map((one) => one.attributes("data-test").slice("raise-change-".length))

describe("the times of a trial", () => {
  it("wakes it by a press where they stand, in the column and in the open part", async () => {
    const { w } = await open()
    expect(w.find("[data-test='raise-wakes']").exists()).toBe(false)
    await w.setProps({ wakes: [{ id: "schedule_builtin", at: 1766512646 }] })
    await w.get("[data-test='raise-row-wakes'] [data-test^='raise-wake-']").trigger("click")
    await w.setProps({ part: "wakes" })
    await w.get("[data-test^='raise-wake-']").trigger("click")
    expect(w.emitted("wake")).toEqual([["schedule_builtin"], ["schedule_builtin"]])
  })
})

describe("what the keeper changed, beside the talk", () => {
  it("is marked, compared, and gone from the files and the marks once taken back", async () => {
    const { w } = await open()
    expect(marked(w)).toEqual(["who", "does"])
    await w.find("[data-test='raise-before-does']").trigger("click")
    const told = w.find("[data-test='raise-compared-does']").text()
    expect(told).toContain("write")
    expect(told, "what stayed is not repeated").not.toContain("read")

    await w.find("[data-test='raise-take-back-does']").trigger("click")
    await flushPromises()
    expect(disk.now.config.tools).toEqual([{ name: "read" }])
    expect(disk.now.config.description).toBe("Reads letters")
    expect(marked(w)).toEqual(["who"])
    w.unmount()
  })

  it("waits with what the user has not saved yet", async () => {
    const { w, store } = await open()
    store.patch("max_messages", 5)
    await flushPromises()
    await w.find("[data-test='raise-take-back-who']").trigger("click")
    await flushPromises()
    expect(marked(w)).toContain("does")
    expect(store.config.description).toBe("Reads mail")
    expect(disk.now.config.description).toBe("Reads letters")
    expect(store.dirty).toBe(true)
    w.unmount()
  })
})

it("offers the keeper a config that cannot be read, and shows the parts once it is mended", async () => {
  const fault = Object.assign(new Error("Line 3 is no YAML"), { code: "invalid_config" })
  creatureAPI.load.mockRejectedValueOnce(fault)
  const { w, store } = await open()
  await w.find("[data-test='parts-mend']").trigger("click")
  expect(w.emitted("mend")).toEqual([["Line 3 is no YAML"]])
  await store.refresh()
  await flushPromises()
  expect(w.find("[data-test='parts-mend']").exists()).toBe(false)
  expect(w.text()).toContain("Reads letters")
  w.unmount()
})
