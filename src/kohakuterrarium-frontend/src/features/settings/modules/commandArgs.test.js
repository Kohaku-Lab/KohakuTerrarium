// @vitest-environment node
import { expect, it } from "vitest"

import { argsOf, argsText } from "./commandArgs"

it.each([
  ["", []],
  ["-y  server ./", ["-y", "server", "./"]],
  ['-y "C:\\Program Files\\x\\" --q', ["-y", "C:\\Program Files\\x\\", "--q"]],
  ['{"a":1} 5" ""', ['{"a":1}', '5"', ""]],
])("reads %j", (text, args) => {
  expect(argsOf(text)).toEqual(args)
})

it("keeps every argument when a server is opened and saved again", () => {
  const args = ["-y", "C:\\my files\\", "", '{"a": "b c"}', '{"a":1}', '"q"', '"', 'x"']
  expect(argsOf(argsText(args))).toEqual(args)
})
