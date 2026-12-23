/**
 * The texts of the interface by language.
 *
 * English is here from the start, another language comes with `loadLocale`: both
 * with the texts the first screen can ask for. `loadLaterTexts` brings the others,
 * and every view opened later waits for them (`lazyView`). A topic
 * file in this folder, or in the session shell's `model/strings/`, needs no
 * registration (see `scripts/vite-texts.mjs`). A topic that only Settings shows
 * lies in `settings/`: its English comes with that page (`@/platform/i18n/settingsTexts.js`),
 * and so it is with `gems/` (`gemsTexts.js`), `accounts/` (`accountsTexts.js`),
 * `studio/` (`studioTexts.js`) and `deletion/` (`deletionTexts.js`).
 */

import { shallowRef } from "vue"

import later from "virtual:kt-texts/later"
import loaders from "virtual:kt-texts/loaders"
import english from "virtual:kt-texts/start/en"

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

/** The languages all of whose texts are here. */
const complete = shallowRef(new Set())
let starting = null

async function completeLanguage(locale) {
  if (complete.value.has(locale)) return
  const { app, session } = (await later[locale]?.()) ?? {}
  Object.assign(messages[locale], app)
  if (session) sessionMessages[locale] = session
  complete.value = new Set([...complete.value, locale])
}

async function startLanguage(locale) {
  const { app, element } = await loaders[locale]()
  elementLocales[locale] = element
  const texts = { ...app }
  if (complete.value.size) {
    const rest = await later[locale]()
    Object.assign(texts, rest.app)
    sessionMessages[locale] = rest.session
    complete.value = new Set([...complete.value, locale])
  }
  addLocale(locale, texts)
}

/** Load a language; at once for one that is here already. Once views were opened, with all its texts. */
export async function loadLocale(locale) {
  if (localeReady(locale)) return
  starting = startLanguage(locale)
  await starting
}

/** Whether every text of the languages in use is here; a reader of it is told when they are. */
export const textsComplete = () => Object.keys(messages).every((one) => complete.value.has(one))

/** Load what the first screen does not ask for, in every language in use. */
export async function loadLaterTexts() {
  while (!textsComplete()) {
    await Promise.all(Object.keys(messages).map(completeLanguage))
    await starting?.catch(() => {})
  }
}
