import { mount } from "@vue/test-utils"
import ElementPlus from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { expect, it } from "vitest"

import "@/platform/i18n/settingsTexts"
import ModelList from "./ModelList.vue"
import { groupPresets } from "./presetModel"

it("marks the presets whose provider is gone, unlike those that only lack a key", () => {
  setActivePinia(createPinia())
  const preset = (provider, more) => ({ provider, name: "m", model: "m", source: "user", ...more })
  const groups = groupPresets([
    preset("gone", { available: false, provider_missing: true }),
    preset("locked", { available: false }),
    preset("ready", { available: true }),
  ])
  const list = mount(ModelList, { props: { groups }, global: { plugins: [ElementPlus] } })
  const marks = Object.fromEntries(
    list.findAll("[data-provider]").map((group) => {
      const mark = group.find("[data-provider-missing]")
      const title = group.find("h3 [title]").attributes("title")
      return [group.attributes("data-provider"), [title, mark.exists() && mark.text()]]
    }),
  )
  expect(marks).toEqual({
    gone: ["Provider missing", "Provider missing"],
    locked: ["no key", false],
    ready: ["Provider ready", false],
  })
})
