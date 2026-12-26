import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"

import { SUPPORTED_LOCALES, useLocaleStore } from "./locale.js"
import { loadLocale } from "@/platform/i18n/locales"

beforeAll(() => Promise.all(SUPPORTED_LOCALES.map(loadLocale)))

beforeEach(() => {
  // jsdom localStorage is cleared between tests via vi.stubGlobal so
  // ``setLocale`` can persist without leaking.
  const map = new Map()
  vi.stubGlobal("localStorage", {
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => map.set(k, String(v)),
    removeItem: (k) => map.delete(k),
    clear: () => map.clear(),
    get length() {
      return map.size
    },
    key: (i) => Array.from(map.keys())[i] ?? null,
  })
  setActivePinia(createPinia())
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("locale store", () => {
  it("setLocale normalises unknown values to default", () => {
    const store = useLocaleStore()
    store.setLocale("xx-YY")
    expect(store.locale).toBe("en")
  })

  it("normalises case-insensitive BCP-47 host tags to a supported locale", () => {
    const store = useLocaleStore()
    store.setLocale("ZH-cn")
    expect(store.locale).toBe("zh-CN")
    store.setLocale("en-US")
    expect(store.locale).toBe("en")
    store.setLocale("  JA  ")
    expect(store.locale).toBe("ja")
  })

  it("setLocale persists to localStorage", () => {
    const store = useLocaleStore()
    store.setLocale("ja")
    expect(store.locale).toBe("ja")
    // hybrid pref writer prefixes the key — just check it's stored.
    const stored = Array.from({ length: localStorage.length }, (_, i) => localStorage.key(i))
    expect(stored.some((k) => k && k.includes("kt-locale"))).toBe(true)
  })

  it("cycle rotates through every supported locale and wraps", () => {
    const store = useLocaleStore()
    store.setLocale(SUPPORTED_LOCALES[0])
    const seen = [store.locale]
    for (let i = 0; i < SUPPORTED_LOCALES.length; i++) {
      store.cycle()
      seen.push(store.locale)
    }
    // After N cycles we should be back to the start.
    expect(seen[seen.length - 1]).toBe(SUPPORTED_LOCALES[0])
    // Every supported locale was visited along the way.
    for (const code of SUPPORTED_LOCALES) {
      expect(seen).toContain(code)
    }
  })
})
