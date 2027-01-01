import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import { useLocaleStore } from "@/platform/i18n/locale"
import { dateText, dayShown } from "@/platform/time/dateText"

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

const LANGUAGES = ["en", "zh-TW", "zh-CN", "ja", "ko", "de"]
it.each([
  ["of last month, over the turn of the year", [2026, 11, 20], [2027, 0, 1], false],
  ["of last February, ten months ago", [2026, 1, 20], [2027, 0, 1], false],
  ["eleven months ago, in the year before", [2026, 1, 1], [2027, 0, 1], true],
  ["of the same day, a year ago", [2026, 0, 1], [2027, 0, 1], true],
  ["of the year's first days, seen in its last", [2027, 0, 2], [2027, 11, 31], false],
  ["of a clock that is ahead, over the turn of the year", [2027, 0, 1], [2026, 11, 31], false],
])("the day %s: with its year only where that says something", (_, day, today, hasYear) => {
  const date = new Date(...day)
  for (const language of LANGUAGES) {
    const text = dateText(date, dayShown(date, new Date(...today)), language)
    expect(text).toContain(String(day[2]))
    expect(text.includes(String(day[0]))).toBe(hasYear)
  }
})
