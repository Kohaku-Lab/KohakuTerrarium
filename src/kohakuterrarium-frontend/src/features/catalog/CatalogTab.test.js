import { flushPromises, shallowMount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const listPackages = vi.hoisted(() => vi.fn())
vi.mock("@/features/catalog/store/marketplaceApi", () => ({ marketplaceAPI: { listPackages } }))
vi.mock("@/platform/api/api", () => ({
  packagesAPI: { list: vi.fn(async () => []) },
  registryAPI: {},
}))

const openWorkspace = vi.hoisted(() => vi.fn())
vi.mock("@/features/studio/app/useStudioWorkspace", () => ({
  useStudioWorkspace: () => ({ openWorkspace }),
}))

import { _resetAppModeForTests, useAppMode } from "@/features/shell/rail/useAppMode"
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

it("goes to Studio with the linked folder, and stays when it cannot be opened", async () => {
  localStorage.clear()
  _resetAppModeForTests()
  listPackages.mockResolvedValue({ packages: [], sources: [] })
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
