// @vitest-environment node
import { expect, it } from "vitest"

import { fromParams } from "@/features/studio/common/options/optionSpecs"

it.each([
  ["list[int]", "numbers"],
  ["list[str] | None", "words"],
  ["Optional[list[dict]]", "json"],
  ["dict[str, list[int]]", "json"],
  ["bool | None", "switch"],
  ["float", "number"],
  ["Literal['soft', 'short'] | None", "choice"],
  ["str", "text"],
])("an option typed %s gets a field for %s", (type_hint, kind) => {
  expect(fromParams([{ name: "one", type_hint }])[0].kind).toBe(kind)
})

it("is called by its sentence, by its name only without one", () => {
  const [said, bare] = fromParams([
    { name: "days", type_hint: "list[int]", description: "Closed days. 0 is Monday." },
    { name: "tone", type_hint: "str" },
  ])
  expect([said.label, said.about, bare.label]).toEqual(["Closed days", "0 is Monday.", "tone"])
})
