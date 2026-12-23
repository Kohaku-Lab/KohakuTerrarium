import { afterEach, describe, expect, it } from "vitest"

import api from "@/platform/api/api"
import { marketplaceAPI } from "@/features/catalog/store/marketplaceApi"

const originalAdapter = api.defaults.adapter

afterEach(() => {
  api.defaults.adapter = originalAdapter
})

function captureRequests() {
  const requests = []
  api.defaults.adapter = async (config) => {
    requests.push({ url: config.url, timeout: config.timeout })
    return { data: {}, status: 200, statusText: "OK", headers: {}, config }
  }
  return requests
}

describe("marketplace API timeouts", () => {
  it("lets the install request run without a client timeout", async () => {
    const requests = captureRequests()
    await marketplaceAPI.install({ spec: "@kt-biome" })
    expect(requests).toEqual([{ url: "/api/catalog/marketplace/install", timeout: 0 }])
    expect(api.defaults.timeout).toBe(30000)
  })

  it("outlasts a refetch of every source on requests that may trigger one", async () => {
    const requests = captureRequests()
    await marketplaceAPI.listPackages()
    await marketplaceAPI.getPackage("kt biome")
    await marketplaceAPI.search({ q: "x" })
    await marketplaceAPI.refresh()
    expect(requests).toEqual([
      { url: "/api/catalog/marketplace/packages", timeout: 120000 },
      { url: "/api/catalog/marketplace/packages/kt%20biome", timeout: 120000 },
      { url: "/api/catalog/marketplace/search", timeout: 120000 },
      { url: "/api/catalog/marketplace/refresh", timeout: 120000 },
    ])
  })

  it("keeps the default timeout for source management", async () => {
    const requests = captureRequests()
    await marketplaceAPI.listSources()
    await marketplaceAPI.addSource({ url: "https://example.com/registry.yaml" })
    await marketplaceAPI.removeSource("example")
    expect(requests.map((r) => r.timeout)).toEqual([30000, 30000, 30000])
  })
})
