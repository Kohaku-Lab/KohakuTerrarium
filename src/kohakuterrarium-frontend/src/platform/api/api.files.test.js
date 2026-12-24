import { afterEach, describe, expect, it, vi } from "vitest"

import api, { filesAPI } from "./api.js"
import { filesAt } from "@/features/session/model/files/filesAt.js"

afterEach(() => {
  vi.restoreAllMocks()
})

describe("the files of a machine", () => {
  it("names the machine in every call, and none for this server's own files", async () => {
    const answer = { data: { free: 5 } }
    const get = vi.spyOn(api, "get").mockResolvedValue(answer)
    const post = vi.spyOn(api, "post").mockResolvedValue(answer)
    const runAll = async (files) => {
      expect(await files.freeSpace("/w")).toBe(5)
      await files.getTree("/w")
      await files.readFile("/w/a")
      await files.readBlob("/w/a")
      await files.writeFile("/w/a", "x")
      await files.upload("/w/a", "x", { replace: true })
      await files.makeFolder("/w/b")
      await files.rename("/w/a", "/w/c")
      await files.remove("/w/b")
      const params = [
        ...get.mock.calls.map(([, config]) => config.params),
        ...post.mock.calls.map(([, , config]) => config.params),
      ]
      get.mockClear()
      post.mockClear()
      return params
    }
    const there = await runAll(filesAt("gpu-box"))
    expect(there).toHaveLength(9)
    expect(there.every((params) => params.node === "gpu-box")).toBe(true)
    for (const here of [undefined, "", "_host"])
      expect((await runAll(filesAt(here))).some((params) => "node" in params)).toBe(false)
  })
})

describe("filesAPI.browseDirectories", () => {
  it("asks for the roots without a path and for a folder with one", async () => {
    const get = vi.spyOn(api, "get").mockResolvedValue({ data: { roots: [] } })
    expect(await filesAPI.browseDirectories()).toEqual({ roots: [] })
    await filesAPI.browseDirectories("C:\\work", { node: "_host" })
    await filesAPI.browseDirectories("/srv", { node: "gpu-box" })
    expect(get.mock.calls.map(([url, config]) => [url, config.params])).toEqual([
      ["/files/browse", {}],
      ["/files/browse", { path: "C:\\work" }],
      ["/files/browse", { path: "/srv", node: "gpu-box" }],
    ])
  })

  it("hands the caller's abort signal to the request", async () => {
    const get = vi.spyOn(api, "get").mockResolvedValue({ data: {} })
    const { signal } = new AbortController()
    await filesAPI.browseDirectories(null, { signal })
    expect(get.mock.lastCall[1].signal).toBe(signal)
  })
})
