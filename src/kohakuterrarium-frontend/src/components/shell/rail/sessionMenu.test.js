import { describe, expect, it } from "vitest"

import { sessionMenuItems } from "./sessionMenu"

describe("sessionMenuItems", () => {
  it("offers Delete only, labelled by the shared key", () => {
    expect(sessionMenuItems((key) => key)).toEqual([{ id: "delete", label: "common.delete" }])
  })
})
