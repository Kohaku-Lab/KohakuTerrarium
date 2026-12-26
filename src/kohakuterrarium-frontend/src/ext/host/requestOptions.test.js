// @vitest-environment node
import { afterEach, expect, it, vi } from "vitest"

import { requestOptions } from "@/ext/host/requestOptions"

afterEach(() => vi.restoreAllMocks())

it("takes what a request may say and names anything else once for each extension", () => {
  const lines = []
  vi.spyOn(console, "warn").mockImplementation((line) => lines.push(line))
  const { signal } = new AbortController()
  const good = { params: { a: 1 }, headers: { b: "c" }, timeout: 0, signal, responseType: "blob" }
  expect(requestOptions("pet", good)).toEqual(good)
  expect(requestOptions("pet", undefined)).toEqual({})
  expect(lines).toEqual([])

  const old = { ...good, adapter: "xhr", validateStatus: () => true, baseURL: undefined }
  for (const pkg of ["pet", "pet", "clock"]) expect(requestOptions(pkg, old)).toEqual(good)
  expect(requestOptions("pet", { responseType: "stream" })).toEqual({})
  expect(lines).toHaveLength(5)
  expect(lines.filter((line) => line.includes("clock"))).toHaveLength(2)
  expect(lines.filter((line) => line.includes("adapter"))).toHaveLength(2)
})
