// @vitest-environment node
import { readFileSync } from "node:fs"
import { expect, it } from "vitest"

import { signsShown } from "./signs"

const CASES = JSON.parse(readFileSync("../../tests/fixtures/hidden_signs.json", "utf-8"))

it.each(CASES)("shows %j as %j", (text, shown) => {
  expect(signsShown(text)).toBe(shown)
})
