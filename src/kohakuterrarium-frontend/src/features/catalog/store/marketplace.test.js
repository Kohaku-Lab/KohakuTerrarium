import { beforeEach, describe, expect, it, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"

import { outdateTables } from "@/platform/ws/serverChanges/tables"
import { useMarketplaceStore } from "./marketplace"

vi.mock("@/features/catalog/store/marketplaceApi", () => {
  const fakeAPI = {
    listPackages: vi.fn(),
    getPackage: vi.fn(),
    search: vi.fn(),
    refresh: vi.fn(),
    listSources: vi.fn(),
    addSource: vi.fn(),
    removeSource: vi.fn(),
    install: vi.fn(),
  }
  return { marketplaceAPI: fakeAPI, default: fakeAPI }
})

import { marketplaceAPI } from "@/features/catalog/store/marketplaceApi"

function _pkg(name, tags = ["creatures"]) {
  return {
    name,
    repo: `https://github.com/Kohaku-Lab/${name}`,
    description: `${name} description`,
    tags,
    author: "Kohaku-Lab",
    license: "LicenseRef-KohakuTerrarium-1.0",
    framework: ">=1.5.0,<2.0.0",
    homepage: "",
    source_alias: "default",
    source_url: "https://raw...",
    versions: [{ tag: "v1.0.0", released: "2026-05-01", yanked: false }],
  }
}

beforeEach(() => {
  setActivePinia(createPinia())
  Object.values(marketplaceAPI).forEach((fn) => fn.mockReset())
})

describe("marketplace store", () => {
  it("fetch is a no-op if already populated unless force is set", async () => {
    marketplaceAPI.listPackages.mockResolvedValue({
      packages: [_pkg("a")],
      sources: [],
    })
    const store = useMarketplaceStore()
    await store.fetch()
    await store.fetch()
    expect(marketplaceAPI.listPackages).toHaveBeenCalledTimes(1)

    await store.fetch({ force: true })
    expect(marketplaceAPI.listPackages).toHaveBeenCalledTimes(2)

    // The sources may be others by now.
    outdateTables()
    await store.fetch()
    expect(marketplaceAPI.listPackages).toHaveBeenCalledTimes(3)
  })

  it("invalidate calls refresh then re-fetches", async () => {
    marketplaceAPI.refresh.mockResolvedValue({ ok: true, packages: 1 })
    marketplaceAPI.listPackages.mockResolvedValue({
      packages: [_pkg("a")],
      sources: [],
    })
    const store = useMarketplaceStore()
    await store.invalidate()
    expect(marketplaceAPI.refresh).toHaveBeenCalledOnce()
    expect(marketplaceAPI.listPackages).toHaveBeenCalledOnce()
    expect(store.packages).toHaveLength(1)
  })

  it("search filters by query + tag", async () => {
    marketplaceAPI.listPackages.mockResolvedValue({
      packages: [_pkg("kt-biome", ["creatures", "tools"]), _pkg("kt-template", ["template"])],
      sources: [],
    })
    const store = useMarketplaceStore()
    await store.fetch()
    expect(store.search({ query: "biome" })).toHaveLength(1)
    expect(store.search({ tag: "template" })[0].name).toBe("kt-template")
    expect(store.search({ query: "kt-", tag: "creatures" })[0].name).toBe("kt-biome")
  })
})
