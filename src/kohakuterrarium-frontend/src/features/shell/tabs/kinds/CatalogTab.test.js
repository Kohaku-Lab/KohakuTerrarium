import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

vi.mock("@/features/catalog/store/marketplaceApi", () => ({
  marketplaceAPI: { listPackages: vi.fn(async () => ({ packages: [], sources: [] })) },
}))
vi.mock("@/platform/api/api", async (importOriginal) => ({
  ...(await importOriginal()),
  packagesAPI: { list: vi.fn(async () => []), look: vi.fn(async () => false) },
}))

import { useTabsStore } from "@/state/tabs/tabs"
import CatalogTab from "./CatalogTab.vue"

const SPEC = { kind: "catalog", id: "catalog" }
let tabs
let wrapper

/** The Library as the shell opens it, asked for with `more`. */
async function open(more = {}) {
  tabs.openTab({ ...SPEC, ...more })
  wrapper = mount(CatalogTab, {
    props: { tab: tabs.byId.catalog },
    global: { stubs: { LibraryModules: true } },
  })
  await flushPromises()
}
const shown = () => wrapper.find("[aria-pressed='true']").attributes("data-test")
const choose = (view) => wrapper.find(`[data-test='library-${view}']`).trigger("click")

function reload() {
  setActivePinia(createPinia())
  tabs = useTabsStore()
}

beforeEach(() => {
  localStorage.clear()
  reload()
})
afterEach(() => wrapper.unmount())

it("opens on the list that was shown last, unless another one is asked for", async () => {
  await open()
  expect(shown()).toBe("library-browse")
  await choose("modules")
  wrapper.unmount()
  reload()
  await open()
  expect(shown()).toBe("library-modules")
  wrapper.unmount()

  await open({ view: "installed" })
  expect(shown()).toBe("library-installed")
  await choose("browse")
  wrapper.unmount()
  await open()
  expect(shown()).toBe("library-browse")
  wrapper.unmount()

  // A list it does not have.
  await open({ view: "pearls" })
  expect(shown()).toBe("library-browse")
})
