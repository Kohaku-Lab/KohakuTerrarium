/**
 * The language of the browser, for as long as nobody has chosen one.
 *
 * A browser that opens KT for the first time shows it in its own language, from the first page
 * on, a login included. That is kept apart from the choice, so that one made on another device
 * wins, and a browser that already shows KT does not change by itself.
 */

import { LANGUAGES } from "@/platform/i18n/languages"
import { OWN, spoken } from "@/platform/i18n/spoken"
import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"

/** The first of `tags` the interface has, or "". */
export const spokenLocale = (tags = navigator.languages || [navigator.language]) =>
  spoken(tags, LANGUAGES)

/** Remember the language of a browser in which nothing of KT is stored yet. */
export function meetBrowser() {
  if (typeof localStorage !== "undefined" && !localStorage.length)
    writeLocalPref(OWN, spokenLocale())
}

/** What `meetBrowser` found, or "". */
export const browserLocale = () => readLocalPref(OWN) || ""
