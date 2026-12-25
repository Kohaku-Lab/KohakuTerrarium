import { computed } from "vue"

import { useLocaleStore } from "@/platform/i18n/locale"
import { hasText, loadAllTexts, messages, textsComplete } from "@/platform/i18n/locales"

/** `text` with `{name}` replaced by the value of that name. */
export function interpolate(text, params = {}) {
  return String(text).replace(/\{(\w+)\}/g, (_, name) => String(params[name] ?? `{${name}}`))
}

function resolveMessage(locale, key) {
  const table = messages[locale] || messages.en
  const message = table[key]
  // Reading whether they are complete draws the text again once they are.
  if (message == null && !textsComplete()) loadAllTexts().catch(() => {})
  return message ?? messages.en[key]
}

export function translate(locale, key, params = {}) {
  const message = resolveMessage(locale, key)
  if (message == null) return key
  if (typeof message === "function") return message(params)
  return interpolate(message, params)
}

/** The words of `key` a user may type, in `locale` and in English; "" for a key without a text. */
export function wordsOf(locale, key) {
  if (!textsComplete()) loadAllTexts().catch(() => {})
  return [...new Set([locale, "en"])].flatMap((one) => messages[one]?.[key] ?? []).join(" ")
}

/** The text of a "clear the way" 409 `code`, or null for one without a text. */
export function conflictCodeText(locale, code) {
  const key = `chat.conflict.${code}`
  return hasText(key) ? translate(locale, key) : null
}

export function translateStatusValue(locale, value, fallback = value) {
  const key = `status.value.${value}`
  const message = resolveMessage(locale, key)
  if (message == null) return fallback
  return typeof message === "function" ? message({ value }) : message
}

export function translateStarterText(locale, kind, id, field, fallback = "") {
  if (!kind || !id || !field) return fallback
  const key = `studio.starters.${kind}.${id}.${field}`
  const message = resolveMessage(locale, key)
  if (message == null) return fallback
  return typeof message === "function" ? message({ kind, id, field }) : message
}

export function translateDriveRegistrationDescription(locale, kind, fallback = "") {
  if (!kind) return fallback
  const key = `settings.drive.registration.${kind}.description`
  const message = resolveMessage(locale, key)
  if (message == null) return fallback
  return typeof message === "function" ? message({ kind }) : message
}

/** What the server says of a command or a skill, in the reader's language where it has one. */
export function translateDescription(locale, descriptionI18n, fallback = "") {
  if (!descriptionI18n || typeof descriptionI18n !== "object") return fallback
  const message = descriptionI18n[locale]
  if (typeof message !== "string") return fallback
  const text = message.trim()
  return text || fallback
}

export function useI18n() {
  const localeStore = useLocaleStore()

  return {
    locale: computed(() => localeStore.locale),
    t: (key, params = {}) => translate(localeStore.locale, key, params),
    statusLabel: (value, fallback = value) =>
      translateStatusValue(localeStore.locale, value, fallback),
    starterText: (kind, id, field, fallback = "") =>
      translateStarterText(localeStore.locale, kind, id, field, fallback),
    driveRegistrationDescription: (kind, fallback = "") =>
      translateDriveRegistrationDescription(localeStore.locale, kind, fallback),
    /** The description of `entry`, in the language of the page where it has one. */
    describe: (entry) =>
      translateDescription(localeStore.locale, entry?.description_i18n, entry?.description || ""),
    localeStore,
  }
}
