import { beforeEach, describe, expect, it, vi } from "vitest"

const shell = vi.hoisted(() => ({ desktop: false }))
vi.mock("@/platform/desktop/hostBridge.js", () => ({ hasDesktopHost: () => shell.desktop }))

import { besideServer, sameComputer } from "./sameComputer.js"

describe("whether the browser is beside KT", () => {
  beforeEach(() => {
    shell.desktop = false
  })

  it.each([
    ["http://localhost:8001", true],
    ["http://127.0.0.1:8001", true],
    ["http://[::1]:8001", true],
    ["http://192.168.1.5:8001", false],
    ["https://localhost.example", false],
    ["nonsense", false],
  ])("%s: %s", (address, expected) => {
    expect(sameComputer(address)).toBe(expected)
    expect(besideServer({ url: address })).toBe(expected)
  })

  it("takes the desktop window for its own KT, not for another server", () => {
    vi.stubGlobal("location", { origin: "tauri://app" })
    expect(besideServer(null)).toBe(false)
    shell.desktop = true
    expect(besideServer(null)).toBe(true)
    expect(besideServer({ url: "http://kt.lan:8001" })).toBe(false)
    vi.unstubAllGlobals()
  })
})
