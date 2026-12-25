import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it } from "vitest"

import "@/platform/i18n/settingsTexts"
import PluginGaps from "./PluginGaps.vue"

beforeEach(() => setActivePinia(createPinia()))

it("says what a guard does not hold, by name, and leaves out what it has no words for", () => {
  const gaps = [
    { what: "commands", names: [], first: true },
    { what: "tools", names: ["peek", "launch"] },
    { what: "of a later version", names: ["x"] },
  ]
  const shown = mount(PluginGaps, { props: { name: "sandbox", gaps } })
  const lines = shown.findAll("[data-gap]")
  expect(lines.map((line) => line.attributes("data-gap"))).toEqual(["commands", "tools"])
  expect(lines[1].text()).toContain("peek, launch")
  // What touches everybody is read without opening anything.
  const fold = shown.find("[data-test='gaps-more']")
  expect(fold.findAll("[data-gap]").map((line) => line.attributes("data-gap"))).toEqual(["tools"])
  expect(shown.text()).not.toContain("settings.moduleInfo")
  const unknown = mount(PluginGaps, { props: { name: "other", gaps } })
  expect(unknown.find("[data-test='gaps']").exists()).toBe(false)
})
