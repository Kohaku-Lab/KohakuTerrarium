import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import { followBrowserLanguage, spokenLocale } from "./browserLanguage"
import { useLocaleStore } from "@/platform/i18n/locale"

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
})
afterEach(() => vi.restoreAllMocks())

it.each([
  [["zh-TW"], "zh-TW"],
  [["zh-Hant-HK"], "zh-TW"],
  [["zh-HK"], "zh-TW"],
  [["zh"], "zh-CN"],
  [["zh-Hans-CN"], "zh-CN"],
  [["fr-FR", "de-AT", "en"], "de"],
  [["fr"], ""],
])("%s is answered in %s", (tags, locale) => expect(spokenLocale(tags)).toBe(locale))

it("follows the browser only where nobody chose a language", async () => {
  vi.spyOn(navigator, "languages", "get").mockReturnValue(["ja-JP"])
  const store = useLocaleStore()
  expect(await followBrowserLanguage()).toBe(true)
  expect(store.locale).toBe("ja")
  await store.setLocale("en")
  expect(await followBrowserLanguage()).toBe(false)
  expect(store.locale).toBe("en")
})
