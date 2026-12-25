import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it } from "vitest"

import "@/platform/i18n/settingsTexts"
import PluginGaps from "./PluginGaps.vue"
import { askedAnchor } from "@/features/settings/store/settingsNav"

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

it("leads from a model without a price to where it is given", async () => {
  const gaps = [{ what: "cost_price", names: ["local/mine@size=small"], first: true }]
  const shown = mount(PluginGaps, { props: { name: "budget", gaps } })
  await shown.get("[data-action='gap-way']").trigger("click")
  expect(askedAnchor.value).toBe("model-price:local/mine")
  // A subscription has none to give.
  const paid = [{ what: "cost_subscription", names: ["codex/gpt-6-sol"], first: true }]
  await shown.setProps({ gaps: paid })
  expect(shown.find("[data-gap]").exists()).toBe(true)
  expect(shown.find("[data-action='gap-way']").exists()).toBe(false)
})
