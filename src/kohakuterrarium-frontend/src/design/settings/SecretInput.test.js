import { mount } from "@vue/test-utils"
import { beforeEach, expect, it } from "vitest"
import { createPinia, setActivePinia } from "pinia"

import SecretInput from "@/design/settings/SecretInput.vue"

beforeEach(() => setActivePinia(createPinia()))

it.each([false, true])(
  "is never a password to the browser, whatever its look (%s)",
  async (small) => {
    const field = mount(SecretInput, {
      props: { small, modelValue: "" },
      attrs: { "data-test": "key" },
    })
    const input = field.get("[data-test=key]")
    expect(input.element.tagName).toBe("INPUT")
    expect(input.attributes()).toMatchObject({
      type: "text",
      autocomplete: "off",
      spellcheck: "false",
    })
    await input.setValue("sk-1")
    expect(field.emitted("update:modelValue").at(-1)).toEqual(["sk-1"])
  },
)

it("shows what is typed once asked, also in a field that was empty at first", async () => {
  const field = mount(SecretInput, { props: { small: true, revealable: true, modelValue: "" } })
  expect(field.find("button").exists()).toBe(false)
  await field.setProps({ modelValue: "sk-1" })
  const eye = field.get("button")
  expect(eye.attributes("aria-pressed")).toBe("false")
  await eye.trigger("click")
  expect(eye.attributes("aria-pressed")).toBe("true")
})
