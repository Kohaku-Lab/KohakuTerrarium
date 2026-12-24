import { describe, expect, it } from "vitest"

import { canMove, isAttention } from "./driveStatus"

describe("driveStatus helpers", () => {
  it("a stopped drive may run again, a finished one may not", () => {
    for (const status of ["draft", "waiting", "blocked", "paused", "cancelled"])
      expect(canMove(status, "active")).toBe(true)
    for (const status of ["completed", "failed", "retired"])
      expect(canMove(status, "active")).toBe(false)
    expect(canMove("cancelled", "paused")).toBe(false)
  })

  it("isAttention flags blocked/failed/orphaned/unavailable/dead-letter", () => {
    expect(isAttention({ status: "active" })).toBe(false)
    expect(isAttention({ status: "blocked" })).toBe(true)
    expect(isAttention({ status: "failed" })).toBe(true)
    expect(isAttention({ status: "active", assignment_state: "orphaned" })).toBe(true)
    expect(isAttention({ status: "active", availability: "registration_disabled" })).toBe(true)
    expect(isAttention({ status: "active" }, { deadLetter: true })).toBe(true)
  })
})
