import { AxiosError } from "axios"
import { expect, it, vi } from "vitest"

const clients = vi.hoisted(() => [])
vi.mock("axios", async (load) => {
  const real = await load()
  const create = (options) => clients[clients.push(real.default.create(options)) - 1]
  return { ...real, default: { ...real.default, create } }
})

import "@/platform/api/api"
import "@/features/studio/api/api"
import "@/features/shell/update/appUpdateApi"

it("every client of the page gives the server's reason", async () => {
  expect(clients).toHaveLength(3)
  for (const client of clients) {
    client.defaults.adapter = (config) => {
      const response = { status: 400, data: { detail: "No such folder" }, headers: {} }
      return Promise.reject(
        new AxiosError("Request failed", "ERR_BAD_REQUEST", config, null, response),
      )
    }
    await expect(client.get("/x")).rejects.toThrow("No such folder")
  }
})
