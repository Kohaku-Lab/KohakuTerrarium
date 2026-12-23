import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/features/canvas/store/pearlsApi", () => ({
  pearlsAPI: { version: vi.fn(), blob: vi.fn() },
}))

import { pearlFile } from "./pearlFile"
import { pearlsAPI } from "./pearlsApi"

const scope = { session: "g1", creature: "c1" }
const pearl = (kind) => ({ scope, pearl_id: "w1", kind, title: "Old" })

describe("pearlFile", () => {
  beforeEach(() => vi.clearAllMocks())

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
    expect(text).toContain("script-src 'unsafe-inline' https://esm.sh")
    expect(text.endsWith("<h1>Sales</h1>")).toBe(true)
  })

  it("takes every other kind as it was kept", async () => {
    const kept = new Blob(["# Plan"])
    pearlsAPI.blob.mockResolvedValue(kept)
    const version = { version_id: "v1", title: "", media_type: "text/markdown" }
    expect(await pearlFile(pearl("doc"), version)).toEqual({ name: "Old.md", blob: kept })
    expect(pearlsAPI.version).not.toHaveBeenCalled()
  })
})
