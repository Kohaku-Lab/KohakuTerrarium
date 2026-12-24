/** What holds for the words of every language: placeholders, spelling, and the keys the code asks for. */

import { beforeAll, describe, expect, it } from "vitest"

import { LANGUAGES } from "@/platform/i18n/languages"
import { loadLocale, messages, sessionMessages } from "@/platform/i18n/locales"
import english from "virtual:kt-texts/session/en"
import accountsEnglish from "virtual:kt-texts/accounts/en"
import deletionEnglish from "virtual:kt-texts/deletion/en"
import gemsEnglish from "virtual:kt-texts/gems/en"
import settingsEnglish from "virtual:kt-texts/settings/en"
import studioEnglish from "virtual:kt-texts/studio/en"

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

it("calls Gems by the name of the product, also when one is meant", () => {
  const single = /(?<![A-Za-z])Gem(?![A-Za-z])/
  const texts = LANGUAGES.flatMap((language) =>
    Object.entries({ ...messages[language], ...sessionMessages[language] }),
  )
  expect(texts.filter(([, text]) => /Gems/.test(text)).length).toBeGreaterThan(100)
  expect(texts.filter(([, text]) => single.test(text))).toEqual([])
  const shown = Object.entries(SOURCES).filter(([, text]) => /"Gem"|>\s*Gem\s*</.test(text))
  expect(shown.map(([path]) => path)).toEqual([])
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

/** The sources that files outside `folder` bring along, up to the parts that load its texts, `loader`. */
function reachedWithout(folder, loader) {
  const queue = Object.keys(SOURCES).filter(
    (path) => !path.startsWith(folder) && !SOURCES[path].includes(loader),
  )
  const seen = new Set(queue)
  for (const path of queue)
    for (const [, target] of SOURCES[path].matchAll(
      /^\s*(?:import|export|\}).* from "([^"]+)"/gm,
    )) {
      const base = target.startsWith("@/")
        ? target.replace("@", "/src")
        : new URL(target, `file://${path}`).pathname
      const file = [base, `${base}.js`, `${base}/index.js`].find((name) => name in SOURCES)
      if (!file || seen.has(file) || SOURCES[file].includes(loader)) continue
      seen.add(file)
      queue.push(file)
    }
  return seen
}

const usesOf = (keys, paths) =>
  [...paths]
    .filter((path) => !path.startsWith("/src/platform/i18n/"))
    .flatMap((path) =>
      keys.filter((key) => SOURCES[path].includes(`"${key}"`)).map((key) => `${path}: ${key}`),
    )

it("shows the texts of Settings only in parts that load them", () => {
  const keys = Object.keys(settingsEnglish)
  expect(keys.length).toBeGreaterThan(100)
  const early = reachedWithout("/src/features/settings/", "i18n/settingsTexts")
  expect(early).toContain("/src/features/settings/audit/AuditCount.vue")
  expect(early).not.toContain("/src/features/settings/SettingsPage.vue")
  // Answers to what somebody did in Settings.
  early.delete("/src/features/settings/remote/remoteAccess.js")
  expect(usesOf(keys, early)).toEqual([])
})

it("shows the texts of Gems only in parts that load them", () => {
  const early = reachedWithout("/src/features/gems/", "i18n/gemsTexts")
  expect(early).toContain("/src/features/gems/lazy.js")
  expect(early).not.toContain("/src/features/gems/page/GemPage.vue")
  expect(usesOf(Object.keys(gemsEnglish), early)).toEqual([])
})

it("shows the texts about accounts only in parts that load them", () => {
  const early = reachedWithout("/src/features/accounts/", "i18n/accountsTexts")
  expect(early).toContain("/src/features/accounts/auth/AuthGate.vue")
  expect(early).not.toContain("/src/features/accounts/admin/UsersPane.vue")
  expect(usesOf(Object.keys(accountsEnglish), early)).toEqual([])
})

it("shows the texts of the Studio app only in parts that load them", () => {
  const early = reachedWithout("/src/features/studio/", "i18n/studioTexts")
  expect(early).toContain("/src/features/studio/app/useStudioWorkspace.js")
  expect(early).not.toContain("/src/features/studio/app/StudioApp.vue")
  expect(usesOf(Object.keys(studioEnglish), early)).toEqual([])
})

it("shows the texts of a deletion only in parts that load them", () => {
  const early = reachedWithout("/src/features/history/list/deletion/", "i18n/deletionTexts")
  for (const path of Object.keys(SOURCES))
    if (path.startsWith("/src/features/canvas/deletion/")) early.delete(path)
  expect(usesOf(Object.keys(deletionEnglish), early)).toEqual([])
})
