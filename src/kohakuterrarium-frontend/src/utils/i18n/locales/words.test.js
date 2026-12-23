/** What holds for the words of every language: placeholders, spelling, and the keys the code asks for. */

import { beforeAll, describe, expect, it } from "vitest"

import { LANGUAGES } from "@/utils/i18n/languages"
import { loadLocale, messages, sessionMessages } from "@/utils/i18n/locales"
import english from "virtual:kt-texts/session/en"
import settingsEnglish from "virtual:kt-texts/settings/en"

const SOURCES = import.meta.glob(["/src/**/*.{vue,js}", "!/src/**/*.test.js"], {
  query: "?raw",
  import: "default",
  eager: true,
})
const placeholders = (text) => [...new Set(text.match(/\{\w+\}/g) || [])].sort()
// German words written without their umlaut or sharp s.
const NO_UMLAUT =
  /\b\w*(?:fuer|ueber|koenn|moeg|moech|loesch|oeffn|aender|schluessel|zurueck|pruef|fuehr|waehl|naech|verfueg|gueltig|muess|groess|schliess|haeng|laeuf|laed|hinzufueg|unterstuetz|ausser|grueb)\w*/gi

beforeAll(() => Promise.all(LANGUAGES.map(loadLocale)))

describe.each(LANGUAGES.filter((language) => language !== "en"))("%s", (language) => {
  it("fills the same placeholders as English", () => {
    const wrong = []
    for (const [table, base] of [
      [messages[language], messages.en],
      [sessionMessages[language], english],
    ])
      for (const [key, text] of Object.entries(table)) {
        if (typeof text !== "string" || typeof base[key] !== "string") continue
        if (placeholders(text).join() !== placeholders(base[key]).join()) wrong.push(key)
      }
    expect(wrong).toEqual([])
  })
})

it("writes German with its umlauts", () => {
  const texts = [...Object.values(messages.de), ...Object.values(sessionMessages.de)]
  const wrong = texts.flatMap((text) => String(text).match(NO_UMLAUT) || [])
  expect(wrong).toEqual([])
})

it("has every text the code asks for", () => {
  const missing = Object.entries(SOURCES).flatMap(([path, text]) =>
    [...text.matchAll(/(?<![\w$.])(?:i18n\.)?t\(\s*["']([\w-]+(?:\.[\w-]+)+)["']/g)]
      .map((match) => match[1])
      .filter(
        (key) => ![key, `drive.${key}`].some((name) => name in messages.en || name in english),
      )
      .map((key) => `${path}: ${key}`),
  )
  expect(missing).toEqual([])
})

it("shows the texts of Settings only in parts that load them", () => {
  const LOADS = /^\/src\/(?:components\/settings\/|utils\/i18n\/|stores\/remoteAccess\.js)/
  const keys = Object.keys(settingsEnglish)
  expect(keys.length).toBeGreaterThan(50)
  const elsewhere = Object.entries(SOURCES).flatMap(([path, text]) =>
    LOADS.test(path)
      ? []
      : keys.filter((key) => text.includes(`"${key}"`)).map((key) => `${path}: ${key}`),
  )
  expect(elsewhere).toEqual([])
})
