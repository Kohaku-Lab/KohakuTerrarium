import { flushPromises, mount, shallowMount } from "@vue/test-utils"
import { ElMessageBox } from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const listPackages = vi.hoisted(() => vi.fn())
const install = vi.hoisted(() => vi.fn())
const snapshot = vi.hoisted(() => vi.fn())
const refresh = vi.hoisted(() => vi.fn(async () => ({})))
const installed = vi.hoisted(() => ({
  list: vi.fn(async () => []),
  look: vi.fn(async () => false),
  update: vi.fn(),
}))
vi.mock("@/features/catalog/store/marketplaceApi", () => ({
  marketplaceAPI: { listPackages, refresh, install },
}))
vi.mock("@/platform/api/api", () => ({
  packagesAPI: { list: installed.list, look: installed.look },
  registryAPI: { update: installed.update },
  runtimeGraphAPI: { snapshot },
}))

import { openStudioWith } from "@/state/tabs/studioDoor"
import { _resetAppModeForTests, useAppMode } from "@/state/tabs/useAppMode"
import CatalogTab from "./CatalogTab.vue"

beforeEach(() => setActivePinia(createPinia()))

it("says why the marketplace does not load, and not that nothing matches", async () => {
  const detail = "Could not reach any configured marketplace source"
  vi.spyOn(console, "error").mockImplementation(() => {})
  listPackages.mockRejectedValueOnce(
    Object.assign(new Error("Request failed with status code 503"), {
      response: { data: { detail } },
    }),
  )
  const w = shallowMount(CatalogTab, { attachTo: document.body })
  await flushPromises()
  const nothing = () => w.findAll("h3").find((h) => h.text() === "No marketplace matches")
  expect(w.text()).toContain(detail)
  expect(w.text()).not.toContain("503")
  expect(nothing().isVisible()).toBe(false)

  listPackages.mockResolvedValueOnce({ packages: [], sources: [] })
  await w.vm.$.setupState.marketplace.fetch({ force: true })
  await flushPromises()
  expect(nothing().isVisible()).toBe(true)
  w.unmount()
})

it("updates a package on its card, marks a withdrawn one, and names the source that is silent", async () => {
  const entry = (name, tag, yanked = false) => ({
    ...{ name, description: "" },
    versions: [{ tag, yanked, fits: true }],
  })
  const packages = [entry("biome", "v2.0.0"), entry("gone", "v1.0.0", true)]
  const sources = [
    { alias: "default", url: "https://a.test/r.yaml" },
    { alias: "Club", url: "https://b.test/r.yaml" },
  ]
  const unanswered = [{ ...sources[1], error: "404" }]
  listPackages.mockResolvedValue({ packages, sources, unanswered })
  // Installed under a name of its own.
  const mine = { name: "my-biome", manifest_name: "biome", version: "1.4.0", updates: true }
  installed.list.mockResolvedValue([mine])
  const w = shallowMount(CatalogTab, { global: { stubs: { CatalogCard: false } } })
  await flushPromises()
  const [biome, gone] = w.findAll(".card")
  expect(biome.find("[data-test=card-installed]").text()).toContain("1.4.0")
  expect(gone.find("[data-test=card-withdrawn]").exists()).toBe(true)
  expect(gone.text()).toContain("Install")

  installed.update.mockImplementation(async () => {
    installed.list.mockResolvedValue([{ ...mine, version: "2.0.0" }])
    return { message: "ok" }
  })
  await biome.find("[data-test=card-update]").trigger("click")
  await flushPromises()
  expect(installed.update).toHaveBeenCalledWith("my-biome", { onNode: "_host" })
  expect(biome.find("[data-test=card-update]").exists()).toBe(false)
  expect(biome.find("[data-test=card-installed]").text()).toContain("2.0.0")

  const silent = () => w.find("[data-test=library-unanswered]")
  expect(silent().text()).toContain("1 of 2 sources did not answer: Club")
  expect(silent().text()).not.toContain("b.test")
  listPackages.mockResolvedValue({ packages, sources, unanswered: [] })
  await silent().find("[data-test=library-retry]").trigger("click")
  await flushPromises()
  expect(silent().exists()).toBe(false)
  installed.list.mockResolvedValue([])
})

it("asks what is newer when it is opened, and shows what came of it", async () => {
  listPackages.mockResolvedValue({ packages: [], sources: [] })
  const plants = { name: "plants", version: "1.0.0", updates: true, newer: null }
  installed.list.mockResolvedValue([plants])
  let answer
  installed.look.mockImplementationOnce(() => new Promise((done) => (answer = done)))
  const w = shallowMount(CatalogTab)
  await flushPromises()
  const shown = () => w.vm.$.setupState.installed
  expect(shown()).toEqual([plants])
  const newer = { version: "1.1.0", linked: false }
  installed.list.mockResolvedValue([{ ...plants, newer }])
  answer(true)
  await flushPromises()
  expect(shown()[0].newer).toEqual(newer)
  w.unmount()
  installed.list.mockResolvedValue([])
})

it("goes to Studio with the linked folder, and stays when it cannot be opened", async () => {
  localStorage.clear()
  _resetAppModeForTests()
  listPackages.mockResolvedValue({ packages: [], sources: [] })
  const openWorkspace = vi.fn()
  openStudioWith({ openWorkspace })
  const { appMode } = useAppMode()
  const w = shallowMount(CatalogTab)
  await flushPromises()
  const { onOpenStudio } = w.vm.$.setupState

  openWorkspace.mockRejectedValueOnce(new Error("the folder is gone"))
  await onOpenStudio({ name: "mine" })
  expect(appMode.value).toBe("terrarium")

  await onOpenStudio({ name: "mine" })
  expect(openWorkspace).toHaveBeenLastCalledWith("@mine")
  expect(appMode.value).toBe("studio")
  _resetAppModeForTests()
})

it("shows only the packages with the tag pressed on a card", async () => {
  const entry = (name, tags) => ({
    ...{ name, tags, description: "" },
    versions: [{ tag: "v1.0.0", fits: true }],
  })
  const packages = [entry("biome", ["creatures"]), entry("lens", ["mcp"])]
  listPackages.mockResolvedValue({ packages, sources: [] })
  const w = mount(CatalogTab, { attachTo: document.body })
  await flushPromises()
  const names = () => w.findAll("h3").map((h) => h.text())
  expect(names()).toEqual(expect.arrayContaining(["biome", "lens"]))
  await w.find(".gem-badge").trigger("click")
  await flushPromises()
  expect(names().filter((name) => ["biome", "lens"].includes(name))).toEqual(["biome"])
  w.unmount()
})

it("gives a copied package the version of the marketplace, and names who uses one before it goes", async () => {
  const entry = { name: "plants", description: "", versions: [{ tag: "v2.0.0", fits: true }] }
  listPackages.mockResolvedValue({ packages: [entry], sources: [] })
  const mine = { name: "plant-shop", manifest_name: "plants", version: "1.0.0", updates: false }
  installed.list.mockResolvedValue([mine, { name: "garden", version: "1.0.0", needs: ["plants"] }])
  const w = shallowMount(CatalogTab)
  await flushPromises()
  const { onUpdate, onUninstall } = w.vm.$.setupState
  const box = vi.spyOn(ElMessageBox, "alert").mockResolvedValue()
  install.mockResolvedValue({ name: "plant-shop", notes: [{ text: "your own changes stay" }] })
  await onUpdate(mine)
  expect(install).toHaveBeenCalledWith({
    spec: "@plants",
    name: "plant-shop",
    onNode: "_host",
  })
  expect(box.mock.calls[0][0]).toBe("your own changes stay")

  // One that stays at the version it was asked for is installed again without it.
  install.mockClear()
  await onUpdate({ ...mine, updates: true, pinned: true })
  expect(install).toHaveBeenCalledTimes(1)
  installed.update.mockReset().mockResolvedValue({ status: "newest" })
  await onUpdate({ ...mine, updates: true, pinned: true, version: "2.0.0" })
  expect(install).toHaveBeenCalledTimes(1)

  snapshot.mockResolvedValue({
    graphs: [{ creatures: [{ name: "bob", config_ref: "@plants/creatures/bob" }] }],
  })
  const ask = vi.spyOn(ElMessageBox, "confirm").mockRejectedValue("cancel")
  await onUninstall(mine)
  expect(ask.mock.calls[0][0]).toContain("bob")
  expect(ask.mock.calls[0][0]).toContain("garden")
  expect(ask.mock.calls[0][0]).not.toContain("Its folder stays")
  await onUninstall({ ...mine, editable: true, path: "/work/plants" })
  expect(ask.mock.calls[1][0]).toContain("Its folder stays: /work/plants")
  installed.list.mockResolvedValue([])
})

it("shows and updates the packages of the machine that was asked for", async () => {
  const biome = { name: "biome", description: "", versions: [{ tag: "v2.0.0", fits: true }] }
  listPackages.mockResolvedValue({ packages: [biome], sources: [] })
  const there = { name: "biome", manifest_name: "biome", version: "1.4.0" }
  installed.list.mockImplementation(async ({ onNode }) => (onNode === "desk" ? [there] : []))
  installed.update.mockReset().mockResolvedValue({ message: "ok" })
  const w = shallowMount(CatalogTab, {
    props: { initialMachine: "desk" },
    global: { stubs: { CatalogCard: false } },
  })
  await flushPromises()
  await w.find("[data-test=card-update]").trigger("click")
  await flushPromises()
  expect(installed.update).toHaveBeenCalledWith("biome", { onNode: "desk" })
})

it("shows what KT recommends first until something is searched for", async () => {
  const packages = ["tea", "kt-agy", "kt-biome"].map((name) => ({
    ...{ name, description: "" },
    versions: [{ tag: "v1.0.0", fits: true }],
  }))
  // One of them is not in the marketplace.
  const recommended = ["kt-biome", "kt-claude-code", "kt-agy"]
  listPackages.mockResolvedValue({ packages, recommended, sources: [], unanswered: [] })
  const w = shallowMount(CatalogTab, { global: { stubs: { CatalogCard: false } } })
  await flushPromises()
  const names = () => w.findAll(".card").map((card) => card.attributes("aria-label"))
  expect(names()).toEqual(["kt-biome", "kt-agy", "tea"])
  expect(w.find("[data-test=library-recommended]").exists()).toBe(true)
  w.vm.$.setupState.query = "kt"
  await flushPromises()
  expect(w.find("[data-test=library-recommended]").exists()).toBe(false)
  expect(names()).toHaveLength(2)
})
