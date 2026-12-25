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

/** Whether there is a text of `key`; English may still be without it while another language has it. */
export const hasText = (key) => Object.values(messages).some((texts) => key in texts)

/** Language → key → text of the session shell, which adds its English when it loads. */
export const sessionMessages = {}

/** Language → Element Plus's own texts, which has English built in. */
export const elementLocales = {}

/** Add a language's texts of the app to `messages`. */
export function addLocale(locale, texts) {
  messages[locale] = texts
}

/** The languages all of whose texts are here. */
const complete = shallowRef(new Set())
let starting = null

/** Whether `translate` can answer in `locale` now; an unknown one is answered in English. */
export function localeReady(locale) {
  // Once views were opened in another language, English may lack the texts of these.
  if (locale === "en") return complete.value.has("en") || !complete.value.size
  return Boolean(messages[locale]) || !loaders[locale]
}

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
  if (locale === "en") return completeLanguage("en")
  starting = startLanguage(locale)
  await starting
}

/** Whether every text of the languages in use is here; a reader of it is told when they are. */
export const textsComplete = () => Object.keys(messages).every((one) => complete.value.has(one))

/** The languages somebody reads. The others have every text, so English is not among them where one of those is. */
function languagesRead() {
  const others = Object.keys(messages).filter((language) => language !== "en")
  return others.length ? others : ["en"]
}

/** Load what the first screen does not ask for, in the languages somebody reads. */
export async function loadLaterTexts() {
  while (!languagesRead().every((one) => complete.value.has(one))) {
    await Promise.all(languagesRead().map(completeLanguage))
    await starting?.catch(() => {})
  }
}

/** The same with English beside another language, for what is looked up or searched in it. */
export async function loadAllTexts() {
  await loadLaterTexts()
  await completeLanguage("en")
}
