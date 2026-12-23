/**
 * The texts of the interface by language.
 *
 * English is always here; another language comes with `loadLocale`. A topic
 * file in this folder, or in the session shell's `model/strings/`, needs no
 * registration (see `scripts/vite-texts.mjs`). A topic that only Settings shows
 * lies in `settings/`: its English comes with that page (`@/platform/i18n/settingsTexts.js`),
 * and so it is with `gems/` (`@/platform/i18n/gemsTexts.js`), `accounts/`
 * (`@/platform/i18n/accountsTexts.js`) and `studio/` (`@/platform/i18n/studioTexts.js`).
 */

import english from "virtual:kt-texts/app/en"
import loaders from "virtual:kt-texts/loaders"

/** Language → key → text of the app; Settings adds its English when it loads. A key missing in a language is answered in English. */
export const messages = { en: english }

/** Language → key → text of the session shell, which adds its English when it loads. */
export const sessionMessages = {}

/** Language → Element Plus's own texts, which has English built in. */
export const elementLocales = {}

/** Add a language's texts of the app to `messages`. */
export function addLocale(locale, texts) {
  messages[locale] = texts
}

/** Whether `translate` can answer in `locale` now; an unknown one is answered in English. */
export function localeReady(locale) {
  return Boolean(messages[locale]) || !loaders[locale]
}

/** Load a language; at once for one that is here already. */
export async function loadLocale(locale) {
  if (localeReady(locale)) return
  const { app, session, element } = await loaders[locale]()
  sessionMessages[locale] = session
  elementLocales[locale] = element
  addLocale(locale, app)
}
