import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import { followBrowserLanguage } from "./browserLanguage"
import { meetBrowser, spokenLocale } from "@/platform/i18n/browserLocale"
import { useLocaleStore } from "@/platform/i18n/locale"
import { _resetUIPrefsForTests } from "@/platform/prefs/uiPrefs"

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  _resetUIPrefsForTests()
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

it("is met in the language of the browser, unless KT was here before", async () => {
  vi.spyOn(navigator, "languages", "get").mockReturnValue(["ja-JP"])
  meetBrowser()
  expect(useLocaleStore().locale).toBe("ja")
  localStorage.clear()
  localStorage.setItem("theme", "dark")
  meetBrowser()
  setActivePinia(createPinia())
  expect(useLocaleStore().locale).toBe("en")
})

it("keeps the language of the first look as the choice of a KT that is new", async () => {
  vi.spyOn(navigator, "languages", "get").mockReturnValue(["ja-JP"])
  meetBrowser()
  expect(await followBrowserLanguage()).toBe(false)
  expect(localStorage.getItem("kt-locale")).toContain("ja")
})

it("keeps English too, which a second device then finds chosen", async () => {
  const speak = vi.spyOn(navigator, "languages", "get").mockReturnValue(["en-US"])
  meetBrowser()
  expect(await followBrowserLanguage()).toBe(false)
  speak.mockReturnValue(["zh-TW"])
  expect(await followBrowserLanguage()).toBe(false)
  expect(useLocaleStore().locale).toBe("en")
})

it("follows the browser only where nobody chose a language", async () => {
  vi.spyOn(navigator, "languages", "get").mockReturnValue(["ja-JP"])
  const store = useLocaleStore()
  expect(await followBrowserLanguage()).toBe(true)
  expect(store.locale).toBe("ja")
  await store.setLocale("en")
  expect(await followBrowserLanguage()).toBe(false)
  expect(store.locale).toBe("en")
})
