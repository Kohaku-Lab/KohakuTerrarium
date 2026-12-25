import { mount } from "@vue/test-utils"
import { expect, it } from "vitest"

import OptionField from "@/features/studio/common/options/OptionField.vue"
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

it.each([
  ["list[int]", [2], "6", [2, 6]],
  ["list[str]", ["2"], "6", ["2", "6"]],
])("a new entry of a %s keeps its type", async (type_hint, modelValue, typed, said) => {
  const [spec] = fromParams([{ name: "days", type_hint }])
  const field = mount(OptionField, { props: { spec, modelValue } })
  await field.get("[data-test=value-new]").setValue(typed)
  await field.get("[data-test=value-add]").trigger("click")
  expect(field.emitted("change")).toEqual([[said]])
  await field.get("[data-test=value-remove]").trigger("click")
  expect(field.emitted("change").at(-1)).toEqual([undefined])
})
