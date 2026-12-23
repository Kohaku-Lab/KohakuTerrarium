import { describe, expect, it } from "vitest"

import { joinLines } from "./guestsApi"

describe("joinLines", () => {
  it("leaves out the address an agent on this machine finds by itself", () => {
    for (const at of ["http://127.0.0.1:8001", "http://localhost:8001/"])
      expect(joinLines("aa-bb", at).join).toBe("kt-link join aa-bb")
  })

  it("names any other address, and always for a machine without KT", () => {
    expect(joinLines("aa-bb", "https://kt.example").join).toBe(
      "kt-link join aa-bb --at https://kt.example",
    )
    expect(joinLines("aa-bb", "http://localhost:9000").join).toContain(
      " --at http://localhost:9000",
    )
    const local = joinLines("aa-bb", "http://localhost:8001/")
    expect(local.fetch).toBe("curl -fsSO http://localhost:8001/api/link/kt-link.py")
    expect(local.run).toBe("python kt-link.py join aa-bb --at http://localhost:8001")
  })
})
