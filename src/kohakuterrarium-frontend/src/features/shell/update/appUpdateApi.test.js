import { describe, expect, it, vi } from "vitest"

const clients = vi.hoisted(() => [])

vi.mock("axios", async (importOriginal) => {
  const real = (await importOriginal()).default
  const create = (...args) => {
    const client = real.create(...args)
    clients.push(client)
    return client
  }
  return { default: { ...real, create } }
})

import { appUpdateAPI } from "@/features/shell/update/appUpdateApi"
import { SLOW_READ_TIMEOUT_MS } from "@/platform/api/apiDeadlines"

function captureRequests() {
  const requests = []
  for (const client of clients) {
    client.defaults.adapter = async (config) => {
      requests.push({ url: config.url, timeout: config.timeout })
      return { data: {}, status: 200, statusText: "OK", headers: {}, config }
    }
  }
  return requests
}

describe("app update request deadlines", () => {
  it("gives the release-feed fetches the slow-read deadline and nothing else", async () => {
    const requests = captureRequests()
    await appUpdateAPI.probeFeed()
    await appUpdateAPI.checkUpdate()
    await appUpdateAPI.getState()
    await appUpdateAPI.startUpdate()
    expect(requests).toEqual([
      { url: "/api/app/feeds/probe", timeout: SLOW_READ_TIMEOUT_MS },
      { url: "/api/app/check", timeout: SLOW_READ_TIMEOUT_MS },
      { url: "/api/app/state", timeout: 30000 },
      { url: "/api/app/update", timeout: 30000 },
    ])
  })
})
