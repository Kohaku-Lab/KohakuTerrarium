/**
 * A text that exists in English exists in every language, or stands in
 * `untranslated.json`: `{ "<languages>": [keys] }`. The list only gets shorter.
 * A group named `v1: <languages>` holds texts that only the v1 shell shows.
 */

import { describe, expect, it } from "vitest"

import { messages } from "@/platform/i18n/locales"
import { SUPPORTED_LOCALES } from "@/platform/i18n/locale"

import untranslated from "./untranslated.json"

const allowed = (locale) =>
  Object.entries(untranslated).flatMap(([locales, keys]) =>
    locales
      .replace(/^[\w-]+: /, "")
      .split(" ")
      .includes(locale)
      ? keys
      : [],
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

  it("has the words for what the server names in English, when another language has them", () => {
    const named = SUPPORTED_LOCALES.flatMap((other) => Object.keys(messages[other]))
    const missing = named.filter((key) => !(key in messages.en) && !(key in messages[locale]))
    expect(missing).toEqual([])
  })
})
