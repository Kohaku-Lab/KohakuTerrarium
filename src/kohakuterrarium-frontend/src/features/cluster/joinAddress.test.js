import { describe, expect, it } from "vitest"

import { labJoinAddress } from "./joinAddress"

describe("labJoinAddress", () => {
  it("is plain ws at the laboratory's own port, whatever the page uses", () => {
    expect(labJoinAddress("https://kt.example/chat?x=1", "0.0.0.0:9100")).toBe(
      "ws://kt.example:9100",
    )
    expect(labJoinAddress("http://10.0.0.1:8001/", "[::]:8100")).toBe("ws://10.0.0.1:8100")
  })

  it("falls back to the default port of the laboratory", () => {
    expect(labJoinAddress("https://kt.example/", null)).toBe("ws://kt.example:8100")
  })
})
