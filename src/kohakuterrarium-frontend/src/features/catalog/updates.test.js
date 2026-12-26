// @vitest-environment node
import { expect, it } from "vitest"

import { isWithdrawn, updateFor } from "./updates"

const versions = (...list) => ({
  versions: list.map((v) => (typeof v === "string" ? { tag: v, fits: true } : v)),
})

it.each([
  ["1.9.0", versions("v1.10.0"), "v1.10.0"],
  ["v1.2.0", versions("1.2"), ""],
  ["2.0.0", versions("v1.9.0"), ""],
  ["2.0.0rc1", versions("v2.0.0"), "v2.0.0"],
  ["2.0.0", versions("v2.0.0-rc.1"), ""],
  ["1.0.0", versions("main"), ""],
  ["?", versions("v1.0.0"), ""],
  ["1.0.0", versions({ tag: "v3.0.0", yanked: true, fits: true }, "v2.0.0"), "v2.0.0"],
  ["1.0.0", versions({ tag: "v3.0.0", fits: false }, "v2.0.0"), "v2.0.0"],
  ["1.0.0", versions({ tag: "v3.0.0", yanked: true }), ""],
  ["1.0.0", null, ""],
])(
  "of an installed %s the update is what an install would take, when that is newer",
  (installed, entry, tag) => {
    expect(updateFor({ version: installed }, entry)).toBe(tag)
  },
)

it("counts the tag a package was taken at before the version its manifest gives", () => {
  const installed = { version: "1.0.0", tag: "v1.2.0" }
  expect(updateFor(installed, versions("v1.2.0"))).toBe("")
  expect(updateFor(installed, versions("v1.3.0"))).toBe("v1.3.0")
})

it("calls a package withdrawn when no version is left", () => {
  expect(isWithdrawn(versions({ tag: "v1", yanked: true }))).toBe(true)
  expect(isWithdrawn(versions({ tag: "v2", yanked: true }, "v1"))).toBe(false)
  expect(isWithdrawn({ versions: [] })).toBe(false)
})
