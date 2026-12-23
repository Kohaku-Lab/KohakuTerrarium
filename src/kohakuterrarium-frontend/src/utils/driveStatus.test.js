import { describe, expect, it } from "vitest"

import {
  actorLabel,
  availabilityDisplay,
  canMove,
  isAttention,
  parseActor,
  statusDisplay,
} from "./driveStatus"

describe("driveStatus helpers", () => {
  it("statusDisplay maps known + unknown statuses", () => {
    expect(statusDisplay("active")).toEqual({ icon: "i-carbon-play-filled-alt", tone: "good" })
    expect(statusDisplay("blocked").tone).toBe("bad")
    expect(statusDisplay("paused").tone).toBe("warn")
    expect(statusDisplay("nonsense")).toEqual({ icon: "i-carbon-help", tone: "neutral" })
  })

  it("a stopped drive may run again, a finished one may not", () => {
    for (const status of ["draft", "waiting", "blocked", "paused", "cancelled"])
      expect(canMove(status, "active")).toBe(true)
    for (const status of ["completed", "failed", "retired"])
      expect(canMove(status, "active")).toBe(false)
    expect(canMove("cancelled", "paused")).toBe(false)
  })

  it("availabilityDisplay is null only when available", () => {
    expect(availabilityDisplay("available")).toBeNull()
    expect(availabilityDisplay("registration_disabled")).toMatchObject({ tone: "bad" })
    expect(availabilityDisplay("registration_incompatible")).toMatchObject({ tone: "bad" })
  })

  it("isAttention flags blocked/failed/orphaned/unavailable/dead-letter", () => {
    expect(isAttention({ status: "active" })).toBe(false)
    expect(isAttention({ status: "blocked" })).toBe(true)
    expect(isAttention({ status: "failed" })).toBe(true)
    expect(isAttention({ status: "active", assignment_state: "orphaned" })).toBe(true)
    expect(isAttention({ status: "active", availability: "registration_disabled" })).toBe(true)
    expect(isAttention({ status: "active" }, { deadLetter: true })).toBe(true)
  })

  it("parseActor + actorLabel split the kind:identity form", () => {
    expect(parseActor("user:alice")).toEqual({ kind: "user", identity: "alice" })
    expect(parseActor("service:pkg/name")).toEqual({ kind: "service", identity: "pkg/name" })
    expect(parseActor("bare")).toEqual({ kind: "", identity: "bare" })
    expect(actorLabel("creature:root")).toBe("root")
    expect(actorLabel(null)).toBe("—")
  })
})
