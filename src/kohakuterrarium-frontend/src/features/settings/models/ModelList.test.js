import { mount } from "@vue/test-utils"
import ElementPlus from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it } from "vitest"

import "@/platform/i18n/settingsTexts"
import { modelGroups } from "./list/modelGroups"
import ModelList from "./ModelList.vue"

const model = (provider, name, more) => ({
  provider,
  name,
  model: name,
  source: "preset",
  built_in: true,
  available: true,
  ...more,
})
const MODELS = [
  ...["a", "b", "c", "d", "e", "f", "g", "h", "i"].map((name) => model("openai", `gpt-${name}`)),
  model("openai", "gpt-own", { source: "user", built_in: false }),
  model("gemini", "gemini-pro", { available: false }),
  model("office", "mixtral", { source: "user", available: false, provider_missing: true }),
]
const BACKENDS = [
  { name: "gemini", backend_type: "openai", built_in: true, available: false },
  {
    name: "house",
    backend_type: "openai",
    built_in: false,
    available: true,
    model_discovery: true,
  },
  {
    name: "openai",
    backend_type: "openai",
    built_in: true,
    available: true,
    model_discovery: true,
  },
]

function show(query = "") {
  const inUse = "openai/gpt-i"
  return mount(ModelList, {
    props: {
      groups: modelGroups(MODELS, BACKENDS, { query, inUse: [inUse] }),
      usesOf: (one) => (`${one.provider}/${one.name}` === inUse ? ["default"] : []),
      query,
    },
    global: { plugins: [ElementPlus] },
  })
}
const names = (part) => part.findAll("[data-model-row]").map((row) => row.get("span > span").text())

beforeEach(() => setActivePinia(createPinia()))

it("says at a provider that its package is behind, and that a list of models is what it lacks", () => {
  const newer = { installed: "0.3.2", version: "0.4.8", linked: false }
  const of = (name, more) => ({
    ...{ name, built_in: false, available: true, package: `kt-${name}`, newer },
    ...more,
  })
  const backends = [
    of("bare"),
    of("listing", { model_discovery: true }),
    of("mine", { available: false, newer: { ...newer, linked: true } }),
    of("current", { newer: null }),
  ]
  const list = mount(ModelList, {
    props: { groups: modelGroups([], backends), usesOf: () => [], query: "" },
    global: { plugins: [ElementPlus] },
  })
  const line = (at) => list.find(`${at} [data-test=older-package]`)
  expect(line("[data-provider=bare]").text()).toContain("0.4.8 can show the list of models")
  expect(line("[data-provider=listing]").text()).toContain("0.4.8 of kt-listing is there")
  expect(line("[data-provider=listing]").find("button").exists()).toBe(true)
  expect(line("[data-locked-provider=mine]").text()).toContain("your own folder")
  expect(line("[data-locked-provider=mine]").find("button").exists()).toBe(false)
  expect(line("[data-provider=current]").exists()).toBe(false)
})

it("shows what can be used first, a long provider by its first models with the ones in use on top", async () => {
  const list = show()
  expect(list.findAll("[data-provider]").map((one) => one.attributes("data-provider"))).toEqual([
    "house",
    "openai",
  ])
  const openai = list.get("[data-provider=openai]")
  expect(names(openai)).toEqual(["gpt-i", "gpt-own", "gpt-a", "gpt-b", "gpt-c", "gpt-d"])
  await openai.get("[data-more-models]").trigger("click")
  expect(names(openai)).toHaveLength(10)
  await list.get("[data-provider=house] [data-provider-add]").trigger("click")
  expect(list.emitted("add")).toEqual([["house"]])
})

it("shows the recommended models first and says which one is newer than an older one", async () => {
  const models = [
    model("openai", "sol-5", { front: false, successor: "openai/sol-6" }),
    model("openai", "sol-6", { front: true }),
    model("openai", "sol-4", { front: false, successor: "openai/sol-6" }),
  ]
  const inUse = "openai/sol-4"
  const list = mount(ModelList, {
    props: {
      groups: modelGroups(models, BACKENDS, { query: "", inUse: [inUse] }),
      usesOf: (one) => (`${one.provider}/${one.name}` === inUse ? ["default"] : []),
      query: "",
    },
    global: { plugins: [ElementPlus] },
  })
  const openai = list.get("[data-provider=openai]")
  expect(names(openai)).toEqual(["sol-4", "sol-6"])
  expect(openai.findAll("[data-newer-model]").map((one) => one.text())).toEqual(["newer: sol-6"])
  await openai.get("[data-more-models]").trigger("click")
  expect(names(openai)).toEqual(["sol-4", "sol-6", "sol-5"])
})

it("keeps a provider without a key on one line, apart from models whose provider is gone", async () => {
  const list = show()
  const locked = list.get("[data-locked-provider=gemini]")
  expect(names(locked)).toEqual([])
  await locked.get("[data-connect]").trigger("click")
  expect(list.emitted("configure")).toEqual([["gemini"]])
  expect(list.findAll("[data-gone-model]").map((one) => one.attributes("data-gone-model"))).toEqual(
    ["office/mixtral"],
  )
})

it("finds a model of any provider, says what is missing for it, and offers to add one that is not there", async () => {
  expect(names(show("gemini-p").get("[data-locked-provider=gemini]"))).toEqual(["gemini-pro"])
  expect(names(show("gpt-h"))).toEqual(["gpt-h"])
  expect(names(show("openai"))).toHaveLength(10)
  const none = show("nowhere")
  await none.get("[data-no-match] button").trigger("click")
  expect(none.emitted("add")).toEqual([[""]])
})
