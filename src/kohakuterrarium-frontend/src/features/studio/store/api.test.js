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

import { RequestError } from "@/platform/api/client"
import { SLOW_READ_TIMEOUT_MS } from "@/platform/api/apiDeadlines"
import { creatureAPI, moduleAPI, workspaceAPI } from "@/features/studio/store/api"
import { onNoWorkspace } from "@/features/studio/store/lostFolder"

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

describe("a server that has started again", () => {
  /** Answers with a 409 until a folder is open there. */
  function server(open = false) {
    const asked = []
    for (const client of clients)
      client.defaults.adapter = async (config) => {
        asked.push(config.url.replace("/api/studio", ""))
        if (config.url.endsWith("/workspace/open")) open = true
        const status = open ? 200 : 409
        const data = open ? { root: "/w" } : { detail: { code: "no_workspace", message: "none" } }
        const answer = { data, status, statusText: "", headers: {}, config }
        if (open) return answer
        throw new RequestError("409", "ERR_BAD_REQUEST", { response: answer })
      }
    return asked
  }

  it("gets back the folder that is open here, once for all that was asked", async () => {
    const asked = server()
    onNoWorkspace(async () => Boolean(await workspaceAPI.open("/w", { unlessOpen: true })))
    await Promise.all([creatureAPI.list(), creatureAPI.list()])
    expect(asked.filter((url) => url === "/workspace/open")).toHaveLength(1)
    expect(asked.filter((url) => url === "/creatures")).toHaveLength(4)
  })

  it("says that none is open where none is open here", async () => {
    const asked = server()
    onNoWorkspace(async () => false)
    await expect(creatureAPI.list()).rejects.toMatchObject({ code: "no_workspace", status: 409 })
    await expect(workspaceAPI.get()).rejects.toMatchObject({ status: 409 })
    expect(asked).toEqual(["/creatures", "/workspace"])
  })
})
