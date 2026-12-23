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

import { SLOW_READ_TIMEOUT_MS } from "@/platform/api/apiDeadlines"
import { moduleAPI } from "@/features/studio/api/api"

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

describe("studio request deadlines", () => {
  it("gives a module load check the slow-read deadline and nothing else", async () => {
    const requests = captureRequests()
    await moduleAPI.check("tools", "my tool")
    await moduleAPI.wiring("tools", "my tool")
    expect(requests).toEqual([
      { url: "/api/studio/modules/tools/my%20tool/check", timeout: SLOW_READ_TIMEOUT_MS },
      { url: "/api/studio/modules/tools/my%20tool/wiring", timeout: 30000 },
    ])
  })
})
