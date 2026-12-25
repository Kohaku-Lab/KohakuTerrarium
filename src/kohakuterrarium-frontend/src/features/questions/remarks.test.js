import { expect, it } from "vitest"

import { isLeftOut, remarksOf, toggleLeftOut } from "./remarks"

it("keeps a part left out in another language, until it is taken in again", () => {
  toggleLeftOut("q_1", "a.png", "Leave this out")
  toggleLeftOut("q_1", "b.png", "Leave this out")
  expect(isLeftOut("q_1", "a.png")).toBe(true)
  toggleLeftOut("q_1", "a.png", "外す")
  expect(isLeftOut("q_1", "a.png")).toBe(false)
  expect(remarksOf("q_1").map((one) => one.place)).toEqual(["b.png"])
})
