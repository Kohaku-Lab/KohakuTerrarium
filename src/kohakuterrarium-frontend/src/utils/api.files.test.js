import { afterEach, describe, expect, it, vi } from "vitest"

import api, { filesAPI } from "./api.js"

afterEach(() => {
  vi.restoreAllMocks()
})

describe("filesAPI.browseDirectories", () => {
  it("asks for the roots without a path and for a folder with one", async () => {
    const get = vi.spyOn(api, "get").mockResolvedValue({ data: { roots: [] } })
    expect(await filesAPI.browseDirectories()).toEqual({ roots: [] })
    await filesAPI.browseDirectories("C:\\work")
    expect(get.mock.calls.map(([url, config]) => [url, config.params])).toEqual([
      ["/files/browse", {}],
      ["/files/browse", { path: "C:\\work" }],
    ])
  })

  it("hands the caller's abort signal to the request", async () => {
    const get = vi.spyOn(api, "get").mockResolvedValue({ data: {} })
    const { signal } = new AbortController()
    await filesAPI.browseDirectories(null, { signal })
    expect(get.mock.lastCall[1].signal).toBe(signal)
  })
})
