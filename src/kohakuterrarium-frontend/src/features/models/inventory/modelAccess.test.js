import { describe, expect, it } from "vitest"

import { accessOf, rowSelectable, selectableRows } from "./modelAccess"

const ROWS = [
  { name: "a1", backend_type: "alpha", exclusive_to: "pkg.mod:Alpha" },
  { name: "b1", backend_type: "beta", exclusive_to: null },
  { name: "c1", backend_type: "gamma" },
]
const names = (rows) => rows.map((r) => r.name)

describe("modelAccess", () => {
  it("reads the creature's class and locked backend from status", () => {
    expect(accessOf({ creature_class: "pkg.mod:Alpha", locked_backend: "alpha" })).toEqual({
      creatureClass: "pkg.mod:Alpha",
      lockedBackend: "alpha",
    })
    expect(accessOf(null)).toEqual({ creatureClass: null, lockedBackend: null })
  })

  it("hides an exclusive backend from creatures of another class", () => {
    expect(names(selectableRows(ROWS, accessOf({})))).toEqual(["b1", "c1"])
    expect(names(selectableRows(ROWS, accessOf({ creature_class: "pkg.mod:Other" })))).toEqual([
      "b1",
      "c1",
    ])
  })

  it("shows an exclusive backend to creatures of its class", () => {
    expect(names(selectableRows(ROWS, accessOf({ creature_class: "pkg.mod:Alpha" })))).toEqual([
      "a1",
      "b1",
      "c1",
    ])
  })

  it("shows only the locked backend to a locked creature", () => {
    const access = accessOf({ creature_class: "pkg.mod:Alpha", locked_backend: "alpha" })
    expect(names(selectableRows(ROWS, access))).toEqual(["a1"])
    expect(rowSelectable({ backend_type: "beta" }, access)).toBe(false)
  })

  it("filters nothing when no row and no creature sets a flag", () => {
    const plain = [{ name: "x", backend_type: "beta" }, { name: "y" }]
    expect(selectableRows(plain, accessOf({}))).toEqual(plain)
    expect(selectableRows(plain, null)).toEqual(plain)
    expect(selectableRows(plain, accessOf({ creature_class: "pkg.mod:Alpha" }))).toEqual(plain)
  })
})
