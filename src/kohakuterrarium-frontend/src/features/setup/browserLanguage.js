/** The language of the browser, for a first run in which nobody has chosen one. */

import { LOCALE_PREF_KEY, SUPPORTED_LOCALES, useLocaleStore } from "@/platform/i18n/locale"
import { getHybridPref } from "@/platform/prefs/uiPrefs"

const TRADITIONAL = /^zh-(?:hant|tw|hk|mo)\b/i

/** The first of `tags` the interface has, or "". */
export function spokenLocale(tags) {
  for (const tag of tags) {
    if (/^zh\b/i.test(tag)) return TRADITIONAL.test(tag) ? "zh-TW" : "zh-CN"
    const [primary] = tag.toLowerCase().split("-")
    if (SUPPORTED_LOCALES.includes(primary)) return primary
  }
  return ""
}

/** Show the interface in the browser's language; whether that changed it. */
export async function followBrowserLanguage() {
  if ((await getHybridPref(LOCALE_PREF_KEY)) != null) return false
  const store = useLocaleStore()
  const wanted = spokenLocale(navigator.languages || [navigator.language])
  if (!wanted || wanted === store.locale) return false
  await store.setLocale(wanted)
  return true
}
