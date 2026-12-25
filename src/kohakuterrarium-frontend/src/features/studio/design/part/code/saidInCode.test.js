import { expect, it } from "vitest"

import { saidInCode } from "@/features/studio/design/part/code/saidInCode"

const CODE = `class Rain:
    """How much rain."""

    description = "How much rain."
`

it("writes the description of a tool and leaves its docstring", () => {
  const next = saidInCode(CODE, "How much rain.", 'Rain, "tomorrow"\nonly')
  expect(next).toBe(CODE.replace('"How much rain."\n', '"Rain, \\"tomorrow\\"\\nonly"\n'))
})

it.each([
  ["one in two places", `a = "x y"\nb = "x y"\n`],
  ["one that is put together", `a = "x "\n"y"\n`],
  ["one that is not there", `a = 1\n`],
])("does not touch %s", (_what, source) => {
  expect(saidInCode(source, "x y", "z")).toBe(null)
})

it("finds one in single quotes", () => {
  expect(saidInCode(`a = 'it\\'s wet'`, "it's wet", "dry")).toBe(`a = "dry"`)
})
