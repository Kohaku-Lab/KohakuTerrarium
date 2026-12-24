import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import { useLocaleStore } from "@/platform/i18n/locale"
import { dateText } from "@/platform/time/dateText"

const evening = new Date(2026, 11, 23, 17, 49)
const clock = { hour: "2-digit", minute: "2-digit" }

beforeEach(() => setActivePinia(createPinia()))
afterEach(() => {
  vi.restoreAllMocks()
  document.documentElement.removeAttribute("lang")
})

it.each([
  ["en", ["zh-TW", "zh", "en-US"], "05:49 PM"],
  ["en", ["en-GB"], "17:49"],
  ["zh-TW", ["en-US"], "下午05:49"],
  ["de", [], "17:49"],
])("KT in %s with a browser in %j writes %s", async (locale, languages, text) => {
  vi.spyOn(navigator, "languages", "get").mockReturnValue(languages)
  await useLocaleStore().setLocale(locale)
  expect(dateText(evening, clock).replace(/\s/g, " ")).toBe(text)
})

it.each([
  undefined,
  {},
  { hourCycle: "h23" },
  { month: "short", day: "numeric" },
  { timeZone: "UTC" },
  { dateStyle: "medium" },
])("writes what the browser writes with %j", (options) => {
  document.documentElement.lang = "en"
  for (const date of [evening, new Date(2024, 0, 1), new Date("no date")])
    expect(dateText(date, options, "de")).toBe(date.toLocaleString("de", options))
})

it("a language that is given comes before the one of the page", () => {
  document.documentElement.lang = "en"
  expect(dateText(evening, { weekday: "long" }, "zh-TW")).toBe("星期三")
})
