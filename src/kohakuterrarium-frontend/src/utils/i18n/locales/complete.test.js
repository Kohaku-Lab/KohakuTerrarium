/**
 * A text that exists in English exists in every language, or stands in
 * `untranslated.json`: `{ "<languages>": [keys] }`. The list only gets shorter.
 */

import { describe, expect, it } from "vitest"

import { messages } from "@/utils/i18n/locales"
import { SUPPORTED_LOCALES } from "@/stores/locale"

import untranslated from "./untranslated.json"

const allowed = (locale) =>
  Object.entries(untranslated).flatMap(([locales, keys]) =>
    locales.split(" ").includes(locale) ? keys : [],
  )

describe.each(SUPPORTED_LOCALES.filter((locale) => locale !== "en"))("%s", (locale) => {
  const known = new Set(allowed(locale))

  it("has every text that English has, but for the listed ones", () => {
    const missing = Object.keys(messages.en).filter((key) => !(key in messages[locale]))
    expect(missing.filter((key) => !known.has(key))).toEqual([])
  })

  it("is listed only for texts it still lacks", () => {
    const done = [...known].filter((key) => key in messages[locale] || !(key in messages.en))
    expect(done).toEqual([])
  })
})
