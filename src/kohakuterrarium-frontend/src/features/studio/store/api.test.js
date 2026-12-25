import { describe, expect, it, vi } from "vitest"

const clients = vi.hoisted(() => [])

vi.mock("@/platform/api/client", async (importOriginal) => {
  const real = await importOriginal()
  const createClient = (...args) => {
    const client = real.createClient(...args)
    clients.push(client)
    return client
  }
  return { ...real, createClient }
})

import { SLOW_READ_TIMEOUT_MS } from "@/platform/api/apiDeadlines"
import { creatureAPI, moduleAPI, workspaceAPI } from "@/features/studio/store/api"
import { nameFolder } from "@/features/studio/store/openFolder"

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

describe("the folder of a window", () => {
  it("is named by all that is asked of it, and by nothing where none is open", async () => {
    const asked = []
    for (const client of clients)
      client.defaults.adapter = async (config) => {
        asked.push(config.headers["X-KT-Folder"])
        return { data: {}, status: 200, statusText: "OK", headers: {}, config }
      }
    let open = null
    nameFolder(() => open)
    await creatureAPI.list()
    open = "C:/茶 room"
    await creatureAPI.save("helper", {})
    await workspaceAPI.get()
    const named = encodeURIComponent("C:/茶 room")
    expect(asked).toEqual([undefined, named, named])
  })
})
