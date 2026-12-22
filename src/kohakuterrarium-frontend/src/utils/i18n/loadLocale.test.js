import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import de from "./locales/de"
import pearls from "./locales/pearls"
import zhTW from "./locales/zh-TW"

// Fresh modules: the test setup loads every language into the shared ones.
let locales, store, translate
beforeEach(async () => {
  vi.resetModules()
  localStorage.clear()
  setActivePinia(createPinia())
  locales = await import("./locales")
  store = await import("@/stores/locale")
  ;({ translate } = await import("@/utils/i18n"))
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
