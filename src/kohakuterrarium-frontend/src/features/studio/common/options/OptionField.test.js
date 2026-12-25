import { mount } from "@vue/test-utils"
import { createPinia } from "pinia"
import { expect, it } from "vitest"

import OptionField from "@/features/studio/common/options/OptionField.vue"
import { fromParams } from "@/features/studio/common/options/optionSpecs"

it.each([
  ["list[int]", [2], "6", [2, 6]],
  ["list[str]", ["2"], "6", ["2", "6"]],
])("a new entry of a %s keeps its type", async (type_hint, modelValue, typed, said) => {
  const [spec] = fromParams([{ name: "days", type_hint }])
  const field = mount(OptionField, {
    props: { spec, modelValue },
    global: { plugins: [createPinia()] },
  })
  await field.get("[data-test=value-new]").setValue(typed)
  await field.get("[data-test=value-add]").trigger("click")
  expect(field.emitted("change")).toEqual([[said]])
  await field.get("[data-test=value-remove]").trigger("click")
  expect(field.emitted("change").at(-1)).toEqual([undefined])
})
