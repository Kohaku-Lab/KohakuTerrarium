/** The page of a session speaks the language of KT: no words stand in its templates. */

import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { nextTick } from "vue"

import { useSessionDetailStore } from "@/features/history/store/sessionDetail"
import FindTab from "@/features/history/viewer/tabs/FindTab.vue"
import OverviewTab from "@/features/history/viewer/tabs/OverviewTab.vue"
import TraceFilters from "@/features/history/viewer/trace/TraceFilters.vue"
import { sessionAPI } from "@/platform/api/api"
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

it("says the turn a session was forked at, where the file knows it", async () => {
  const detail = useSessionDetailStore()
  const global = { stubs: { SessionIdentityCard: true } }
  const fork = { parent_session_id: "before", fork_point: 9 }
  detail.summary = { lineage: { fork: { ...fork, fork_turn: 2 } }, totals: { turns: 3 } }
  const page = mount(OverviewTab, { global })
  expect(page.text()).toContain("Forked from before at turn 2")
  detail.summary = { lineage: { fork }, totals: { turns: 3 } }
  await nextTick()
  expect(page.text()).toContain("Forked from before")
  expect(page.text()).not.toMatch(/at turn/)
})

it.each([
  ["away", true, "machine away"],
  ["crash", true, "cut off"],
  [null, true, "running"],
  ["user", false, "completed"],
])("says of a session that ended by %s what the list says", async (reason, live, said) => {
  const detail = useSessionDetailStore()
  detail.name = "s1"
  const index = { meta: {}, lifecycle: { live }, stop_reason: reason }
  vi.spyOn(sessionAPI, "getHistoryIndex").mockResolvedValueOnce(index)
  await detail.loadMeta()
  detail.summary = { status: reason === "user" ? "completed" : "running", totals: {} }
  const page = mount(OverviewTab, { global: { stubs: { SessionIdentityCard: true } } })
  expect(page.get("[data-test=overview-status]").text()).toBe(said)
})
