import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import core from "@/features/session/model/strings/core"

import de from "./locales/de"
import pearls from "./locales/pearls"
import remote from "./locales/settings/remote"
import zhTW from "./locales/zh-TW"

// Fresh modules: the test setup loads every language into the shared ones.
let locales, store, translate, v2
beforeEach(async () => {
  vi.resetModules()
  localStorage.clear()
  setActivePinia(createPinia())
  locales = await import("./locales")
  store = await import("@/platform/i18n/locale")
  ;({ translate } = await import("@/platform/i18n/i18n"))
  v2 = await import("@/features/session/model/v2Strings")
})

const someKey = (table) => Object.keys(table).find((key) => typeof table[key] === "string")

describe("languages on demand", () => {
  it("starts with English only", () => {
    expect(Object.keys(locales.messages)).toEqual(["en"])
    expect(locales.localeReady("en")).toBe(true)
    expect(locales.localeReady("zh-TW")).toBe(false)
  })

  it("loads a language with everything the smaller dictionaries add", async () => {
    await locales.loadLocale("zh-TW")
    const key = someKey(zhTW)
    const added = someKey(pearls["zh-TW"])
    expect(locales.messages["zh-TW"][key]).toBeTruthy()
    expect(translate("zh-TW", added)).toBe(pearls["zh-TW"][added])
    expect(locales.messages.de).toBeUndefined()
  })

  it("has the English of Settings once Settings loads, and a language with it", async () => {
    const key = someKey(remote.en)
    expect(translate("en", key)).toBe(key)
    await locales.loadLocale("de")
    expect(translate("de", key)).toBe(remote.de[key])
    await import("@/platform/i18n/settingsTexts")
    expect(translate("en", key)).toBe(remote.en[key])
    expect(translate("de", key)).toBe(remote.de[key])
  })

  it("loads the session shell's texts with the same language", async () => {
    const key = someKey(core["zh-TW"])
    expect(Object.keys(v2.V2_STRINGS)).toEqual(["en"])
    expect(v2.translate("zh-TW", key)).toBe(core.en[key])
    await locales.loadLocale("zh-TW")
    expect(v2.translate("zh-TW", key)).toBe(core["zh-TW"][key])
    expect(Object.keys(v2.V2_STRINGS).sort()).toEqual(["en", "zh-TW"])
  })

  it("answers in English what a language lacks", async () => {
    await locales.loadLocale("de")
    const missing = Object.keys(locales.messages.en).find(
      (key) => typeof locales.messages.en[key] === "string" && !(key in locales.messages.de),
    )
    expect(translate("de", missing)).toBe(translate("en", missing))
  })

  it("never shows a key while the language changes", async () => {
    const key = someKey(core.ja)
    const locale = store.useLocaleStore()
    const switched = locale.setLocale("ja")
    expect(v2.translate(locale.locale, key)).toBe(core.en[key])
    await switched
    expect(v2.translate(locale.locale, key)).toBe(core.ja[key])
  })

  it("loads the remembered language before the first screen", async () => {
    localStorage.setItem("kt-locale", "de")
    await store.loadPreferredLocale()
    expect(store.useLocaleStore().locale).toBe("de")
    const key = Object.keys(de).find((k) => de[k] !== locales.messages.en[k])
    expect(translate("de", key)).toBe(de[key])
  })

  it("switches the screen only once the texts are here", async () => {
    const locale = store.useLocaleStore()
    const switched = locale.setLocale("ja")
    expect(locale.locale).toBe("en")
    await switched
    expect(locale.locale).toBe("ja")
    expect(document.documentElement.lang).toBe("ja")
  })

  it("ends on the language chosen last", async () => {
    const locale = store.useLocaleStore()
    const first = locale.setLocale("ko")
    locale.setLocale("en")
    await first
    expect(locale.locale).toBe("en")
  })
})
