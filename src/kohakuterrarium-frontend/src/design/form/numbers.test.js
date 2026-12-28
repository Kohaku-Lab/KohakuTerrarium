import { mount } from "@vue/test-utils"
import { ElInputNumber } from "element-plus"
import { nextTick } from "vue"
import { expect, it } from "vitest"

import KInput from "./KInput.vue"
import NumberInput from "./NumberInput.vue"

const global = { components: { ElInputNumber } }

it.each([
  ["a round number beside steps counted from 1", { modelValue: 100000, min: 1, step: 10000 }],
  ["a price with cents", { modelValue: 0.25, min: 0 }],
])("the browser takes %s", async (_, props) => {
  const field = mount(NumberInput, { props, global })
  const input = field.find("input").element
  expect(input.value).toBe(String(props.modelValue))
  expect(input.validity.valid).toBe(true)
  await field.setProps({ step: 7 })
  await nextTick()
  expect(input.validity.valid).toBe(true)
})

it("still steps by its own step", async () => {
  const field = mount(NumberInput, { props: { modelValue: 100000, min: 1, step: 10000 }, global })
  await field.find("input").trigger("keydown", { code: "ArrowUp", key: "ArrowUp" })
  expect(field.findComponent(ElInputNumber).emitted("update:modelValue")).toEqual([[110000]])
})

it("a plain field takes a fraction", () => {
  expect(
    mount(KInput, { props: { modelValue: 0.7, type: "number" } }).find("input").element.validity
      .valid,
  ).toBe(true)
})
