/**
 * Strings of the v2 session shell. Each area owns one topic file under
 * `strings/`, in every language; the one the user chose is loaded with the
 * texts of the app. `useV2T()` returns t(key, params) for the current app
 * locale, falling back to English, then to the key. `{name}` placeholders
 * take params; a text that changes with a number is a function of them.
 */

import english from "virtual:kt-texts/session/en"

import { useLocaleStore } from "@/platform/i18n/locale"
import { sessionMessages } from "@/platform/i18n/locales"

/** Locale → key → text, for the languages loaded so far. */
export const V2_STRINGS = sessionMessages
V2_STRINGS.en = english

export function translate(locale, key, params = null) {
  const raw = V2_STRINGS[locale]?.[key] ?? V2_STRINGS.en[key] ?? key
  if (typeof raw === "function") return raw(params ?? {})
  if (!params) return raw
  return raw.replace(/\{(\w+)\}/g, (m, name) => (name in params ? String(params[name]) : m))
}

export function useV2T() {
  const locale = useLocaleStore()
  return (key, params) => translate(locale.locale, key, params)
}
