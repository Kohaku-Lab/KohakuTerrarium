import { afterEach, describe, expect, it } from "vitest"

import api from "@/utils/api"
import { marketplaceAPI } from "@/utils/marketplaceApi"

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

  it("keeps the default timeout for other marketplace requests", async () => {
    const requests = captureRequests()
    await marketplaceAPI.listPackages()
    expect(requests).toEqual([{ url: "/api/catalog/marketplace/packages", timeout: 30000 }])
  })
})
