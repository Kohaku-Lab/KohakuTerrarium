/** The page of a session speaks the language of KT: no words stand in its templates. */

import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it } from "vitest"

import FindTab from "@/features/history/viewer/tabs/FindTab.vue"
import TraceFilters from "@/features/history/viewer/trace/TraceFilters.vue"
import { loadLocale } from "@/platform/i18n/locales"
import { useLocaleStore } from "@/platform/i18n/locale"

const PAGES = import.meta.glob("./**/*.vue", { query: "?raw", import: "default", eager: true })

beforeEach(() => setActivePinia(createPinia()))
afterEach(() => useLocaleStore().setLocale("en"))

it("has no words of its own in a template", () => {
  const found = Object.entries(PAGES).flatMap(([path, source]) => {
    const template = source
      .slice(0, source.lastIndexOf("</template>"))
      .replace(/<!--.*?-->/gs, "")
      .replace(/\{\{.*?\}\}/gs, "")
    const texts = [...template.matchAll(/(?<!=)>([^<>"]*)</g)]
    const spoken = [...template.matchAll(/\s(?:title|placeholder|alt|aria-label)="([^"]*)"/g)]
    return [...texts, ...spoken]
      .map(([, text]) => text.trim())
      .filter((text) => /[A-Za-z]{2}/.test(text))
      .map((text) => `${path}: ${text}`)
  })
  expect(found).toEqual([])
})

it("names the types of events in the language of the page", async () => {
  await loadLocale("de")
  useLocaleStore().setLocale("de")
  const props = { modelValue: { typeChips: [] } }
  for (const page of [mount(TraceFilters, { props }), mount(FindTab)]) {
    expect(page.text()).toContain("Sub-Agent")
    expect(page.text()).not.toContain("sessionViewer.")
  }
})
