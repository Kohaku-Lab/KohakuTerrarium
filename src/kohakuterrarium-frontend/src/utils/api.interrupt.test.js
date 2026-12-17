// Send-now wiring: interruptCreature passes the queued message id as the
// ``event_id`` query parameter only when an event id is given.
import { beforeEach, describe, expect, it, vi } from "vitest"

import api, { terrariumAPI } from "./api.js"

beforeEach(() => {
  vi.restoreAllMocks()
})

describe("terrariumAPI.interruptCreature — send-now event_id param", () => {
  it("sends event_id as a query param when an event id is given", async () => {
    const post = vi.spyOn(api, "post").mockResolvedValue({ data: {} })
    await terrariumAPI.interruptCreature("g", "main", "b")
    const [url, body, config] = post.mock.calls[0]
    expect(url).toBe("/sessions/g/creatures/main/interrupt")
    expect(body).toBeNull()
    expect(config).toEqual({ params: { event_id: "b" } })
  })

  it("passes no config when no event id is given", async () => {
    const post = vi.spyOn(api, "post").mockResolvedValue({ data: {} })
    await terrariumAPI.interruptCreature("g", "main")
    const [url, , config] = post.mock.calls[0]
    expect(url).toBe("/sessions/g/creatures/main/interrupt")
    expect(config).toBeUndefined()
  })

  it("returns the response data as-is", async () => {
    const payload = { status: "interrupted", promoted: true }
    vi.spyOn(api, "post").mockResolvedValue({ data: payload })
    expect(await terrariumAPI.interruptCreature("g", "main", "b")).toBe(payload)
  })
})
