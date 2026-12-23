import { afterEach, describe, expect, it } from "vitest"

import api, { registryAPI } from "@/platform/api/api"

const originalAdapter = api.defaults.adapter

afterEach(() => {
  api.defaults.adapter = originalAdapter
})

function captureRequests() {
  const requests = []
  api.defaults.adapter = async (config) => {
    requests.push({ url: config.url, data: config.data, timeout: config.timeout })
    return { data: {}, status: 200, statusText: "OK", headers: {}, config }
  }
  return requests
}

describe("registry API timeouts", () => {
  it("lets requests that install dependencies run without a client timeout", async () => {
    const requests = captureRequests()
    await registryAPI.install("https://example.com/pack.git", "pack")
    await registryAPI.update("my pack")
    await registryAPI.updateAll()
    expect(requests).toEqual([
      {
        url: "/api/registry/install",
        data: JSON.stringify({ url: "https://example.com/pack.git", name: "pack" }),
        timeout: 0,
      },
      { url: "/api/registry/my%20pack/update", data: undefined, timeout: 0 },
      { url: "/api/registry/update-all", data: undefined, timeout: 0 },
    ])
    expect(api.defaults.timeout).toBe(30000)
  })

  it("keeps the default timeout for other registry requests", async () => {
    const requests = captureRequests()
    await registryAPI.listLocal()
    await registryAPI.listRemote()
    expect(requests.map((r) => r.timeout)).toEqual([30000, 30000])
  })
})
