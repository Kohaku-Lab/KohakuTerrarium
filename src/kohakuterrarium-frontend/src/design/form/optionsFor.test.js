// @vitest-environment node
import { expect, it } from "vitest"

import { optionsFor } from "./optionsFor"

it("offers the current number in its place", () => {
  expect(optionsFor([0, 4, 8], 5)).toEqual(["0", "4", "5", "8"])
  expect(optionsFor([0, 4], null)).toEqual(["0", "4"])
})
