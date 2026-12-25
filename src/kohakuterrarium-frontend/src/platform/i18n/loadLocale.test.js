import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { computed } from "vue"

import core from "@/platform/i18n/locales/session/core"

import de from "./locales/languages/de"
import pearls from "./locales/canvas/pearls"
import remote from "./locales/settings/remote"
import zhTW from "./locales/languages/zh-TW"

// The texts of the build: those the first screen can ask for, and all others.
const { others } = vi.hoisted(() => ({ others: { load: null } }))
vi.mock("virtual:kt-texts/later", async (original) => {
  const whole = (await original()).default
  const rest = (locale) => async () => {
    const [texts] = await Promise.all([whole[locale](), others.load?.()])
    return { ...texts, app: { ...texts.app, "test.later": `later in ${locale}` } }
  }
  return { default: Object.fromEntries(Object.keys(whole).map((one) => [one, rest(one)])) }
})

// Fresh modules: the test setup loads every language into the shared ones.
let locales, store, translate, v2
beforeEach(async () => {
  vi.resetModules()
  localStorage.clear()
  others.load = null
  setActivePinia(createPinia())
  locales = await import("./locales")
  store = await import("@/platform/i18n/locale")
  ;({ translate } = await import("@/platform/i18n/i18n"))
  v2 = await import("@/platform/i18n/sessionTexts")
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

  it("brings the session shell's texts with the first view that opens", async () => {
    const key = someKey(core["zh-TW"])
    expect(Object.keys(v2.V2_STRINGS)).toEqual(["en"])
    expect(v2.translate("zh-TW", key)).toBe(core.en[key])
    await Promise.all([locales.loadLaterTexts(), locales.loadLocale("zh-TW")])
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
    await locales.loadLaterTexts()
    const switched = locale.setLocale("ja")
    expect(v2.translate(locale.locale, key)).toBe(core.en[key])
    await switched
    expect(v2.translate(locale.locale, key)).toBe(core.ja[key])
    expect(translate("ja", "test.later")).toBe("later in ja")
  })

  it("draws a text again that was asked for before it came", async () => {
    let arrive
    others.load = () => new Promise((resolve) => (arrive = resolve))
    const shown = computed(() => translate("en", "test.later"))
    expect(shown.value).toBe("test.later")
    await vi.waitFor(() => expect(arrive).toBeTruthy())
    arrive()
    await vi.waitFor(() => expect(shown.value).toBe("later in en"))
  })

  it("draws English only until the reader's own language came", async () => {
    let arrive
    await locales.loadLocale("de")
    locales.messages.en["test.later"] = "in English"
    others.load = () => new Promise((resolve) => (arrive = resolve))
    const shown = computed(() => translate("de", "test.later"))
    expect(shown.value).toBe("in English")
    await vi.waitFor(() => expect(arrive).toBeTruthy())
    others.load = null
    arrive()
    await vi.waitFor(() => expect(shown.value).toBe("later in de"))
  })

  it("leaves the later English texts of a reader of another language until they are looked up", async () => {
    await locales.loadLocale("de")
    await locales.loadLaterTexts()
    expect(translate("de", "test.later")).toBe("later in de")
    expect(locales.hasText("test.later")).toBe(true)
    expect(locales.messages.en["test.later"]).toBeUndefined()
    const { refusalInResult } = await import("@/features/chat/message/refused/refusal")
    const locale = store.useLocaleStore()
    await locale.setLocale("de")
    await locale.setLocale("en")
    expect(translate(locale.locale, "test.later")).toBe("later in en")
    const said = locales.messages.en["chat.refused.title.key"]
      .replace("{service}", "OpenAI")
      .replace("{model}", "a model")
    expect(refusalInResult(`ERROR: ${said}.`)?.refusal.kind).toBe("key")
  })

  it("tries again when the other texts could not be loaded", async () => {
    others.load = () => Promise.reject(new Error("no line"))
    await expect(locales.loadLaterTexts()).rejects.toThrow("no line")
    others.load = null
    await locales.loadLaterTexts()
    expect(translate("en", "test.later")).toBe("later in en")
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
