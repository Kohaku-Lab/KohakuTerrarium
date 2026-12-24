import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/features/canvas/store/pearlsApi", () => ({
  pearlsAPI: { version: vi.fn(), blob: vi.fn() },
}))

vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  settingsAPI: { getUIPrefs: vi.fn() },
}))

vi.mock("@/platform/api/workspaceFiles", async (original) => ({
  ...(await original()),
  readWorkspaceImage: vi.fn(),
}))

import { settingsAPI } from "@/platform/api/api"
import { readWorkspaceImage } from "@/platform/api/workspaceFiles"

import { pearlFile } from "./pearlFile"
import { pearlsAPI } from "./pearlsApi"

const scope = { session: "g1", creature: "c1" }
const pearl = (kind) => ({ scope, pearl_id: "w1", kind, title: "Old" })

describe("pearlFile", () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    settingsAPI.getUIPrefs.mockResolvedValue({
      values: { "kt.page.hosts": { pages: { w1: ["tiles.example"], w2: ["other.example"] } } },
    })
  })

  it("puts the data and the saved state of a page into its file", async () => {
    pearlsAPI.version.mockResolvedValue({
      title: "Sales",
      html: "<h1>Sales</h1>",
      data: { q: ["</script>", 3] },
      state: { tab: 2 },
      allowed_hosts: ["esm.sh"],
    })
    const version = { version_id: "v3", title: "Sales", media_type: "text/html" }
    const { name, blob } = await pearlFile(pearl("page"), version)
    expect([name, blob.type]).toEqual(["Sales.html", "text/html"])
    expect(pearlsAPI.version).toHaveBeenCalledWith(scope, "w1", "v3")
    const text = await blob.text()
    expect(text).toContain('"data":{"q":["\\u003c/script\\u003e",3]}')
    expect(text).toContain('"state":{"tab":2}')
    expect(text).toContain("script-src 'unsafe-inline' https://esm.sh https://tiles.example")
    expect(text).not.toContain("other.example")
    expect(text.endsWith("<h1>Sales</h1>")).toBe(true)
  })

  it("puts the pictures a page names into its file, as far as they can be read", async () => {
    pearlsAPI.version.mockResolvedValue({
      title: "Photos",
      html: '<img src="shown.png"><img src="lake.png"><img src="gone.png">',
    })
    readWorkspaceImage.mockImplementation(async (_, path) => {
      if (path === "gone.png") throw new Error("missing")
      return new Blob(["x"], { type: "image/png" })
    })
    const from = { session: "g1", creature: "running" }
    const { blob } = await pearlFile(
      pearl("page"),
      { version_id: "v1" },
      {
        from,
        shown: { "shown.png": "data:image/png;base64,AA" },
      },
    )
    expect(readWorkspaceImage.mock.calls).toEqual([
      [from, "lake.png"],
      [from, "gone.png"],
    ])
    expect(await blob.text()).toContain(
      '"files":{"shown.png":"data:image/png;base64,AA","lake.png":"data:image/png;base64,eA=="}',
    )
  })

  it("takes every other kind as it was kept", async () => {
    const kept = new Blob(["# Plan"])
    pearlsAPI.blob.mockResolvedValue(kept)
    const version = { version_id: "v1", title: "", media_type: "text/markdown" }
    expect(await pearlFile(pearl("doc"), version)).toEqual({ name: "Old.md", blob: kept })
    expect(pearlsAPI.version).not.toHaveBeenCalled()
  })
})
