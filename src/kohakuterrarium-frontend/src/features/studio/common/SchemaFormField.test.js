import { mount } from "@vue/test-utils"
import { expect, it } from "vitest"

import SchemaFormField from "@/features/studio/common/SchemaFormField.vue"

it.each([
  ["list[int]", "2\n6", [2, 6]],
  ["list[str]", "2\n6", ["2", "6"]],
])("a %s is written as one line per value and keeps their type", async (type_hint, typed, said) => {
  const field = mount(SchemaFormField, {
    props: { param: { name: "days", type_hint }, modelValue: [2] },
  })
  await field.get("textarea").setValue(typed)
  await field.get("textarea").trigger("change")
  expect(field.emitted("change").at(-1)).toEqual([said])
})
