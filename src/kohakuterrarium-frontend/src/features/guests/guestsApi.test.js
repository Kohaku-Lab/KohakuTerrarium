import { expect, it } from "vitest"

import { isLoopback } from "./guestsApi"

it("tells the addresses only this computer reaches", () => {
  for (const at of ["http://127.0.0.1:8001", "http://localhost:9000/", "http://[::1]:8001"])
    expect(isLoopback(at)).toBe(true)
  for (const at of ["https://kt.example", "http://192.168.1.5:8001"])
    expect(isLoopback(at)).toBe(false)
})
