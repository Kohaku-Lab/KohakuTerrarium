import { mount } from "@vue/test-utils"
import { expect, it } from "vitest"

import SecretInput from "@/design/text/SecretInput.vue"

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
