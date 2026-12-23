import { describe, expect, it } from "vitest"

import { joinEncryption, labJoinAddress } from "./joinAddress"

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

describe("joinEncryption", () => {
  it.each([
    ["wss://kt.example/lab", "encrypted"],
    ["ws://192.168.1.10:8100", "unencrypted"],
    ["ws://kt.example:8100", "unencrypted"],
    ["ws://127.0.0.1:8100", ""],
    ["ws://localhost:8100", ""],
    ["ws://[::1]:8100", ""],
    ["wss", ""],
    ["", ""],
  ])("%s: %s", (address, said) => {
    expect(joinEncryption(address)).toBe(said)
  })
})
