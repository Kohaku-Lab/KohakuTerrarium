import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { expect, it } from "vitest"

import SessionJar from "./SessionJar.vue"

it("shows no words but tells a screen reader how many creatures there are", () => {
  setActivePinia(createPinia())
  const creatures = Array.from({ length: 12 }, (_, i) => ({ id: `${i}`, name: `c${i}` }))
  const w = mount(SessionJar, { props: { creatures } })
  expect(w.text()).toBe("")
  expect(w.attributes()).toMatchObject({ role: "img", "aria-label": "12 creatures" })
  expect(w.attributes("aria-hidden")).toBeUndefined()
})
