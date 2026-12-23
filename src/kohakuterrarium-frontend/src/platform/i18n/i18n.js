import { computed } from "vue"

import { useLocaleStore } from "@/platform/i18n/locale"
import { messages } from "@/platform/i18n/locales"

function interpolate(text, params = {}) {
  return String(text).replace(/\{(\w+)\}/g, (_, name) => String(params[name] ?? `{${name}}`))
}

function resolveMessage(locale, key) {
  const table = messages[locale] || messages.en
  return table[key] ?? messages.en[key]
}

export function translate(locale, key, params = {}) {
  const message = resolveMessage(locale, key)
  if (message == null) return key
  if (typeof message === "function") return message(params)
  return interpolate(message, params)
}

/** The text of a "clear the way" 409 `code`, or null for one without a text. */
export function conflictCodeText(locale, code) {
  const key = `chat.conflict.${code}`
  return key in messages.en ? translate(locale, key) : null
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

const BUILTIN_PLUGIN_COMMAND_ORIGINS = new Set(["goal"])

export function translateSlashCommandDescription(locale, name, source, origin, fallback = "") {
  if (!name) return fallback
  const builtin =
    source === "builtin" ||
    (source === "plugin" && Boolean(origin) && BUILTIN_PLUGIN_COMMAND_ORIGINS.has(origin))
  if (!builtin) return fallback
  const message = resolveMessage(locale, `chat.slash.command.${name}.description`)
  if (typeof message !== "string" || !message) return fallback
  return message
}

export function translateSkillDescription(locale, descriptionI18n, fallback = "") {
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
    slashCommandDescription: (name, source, origin, fallback = "") =>
      translateSlashCommandDescription(localeStore.locale, name, source, origin, fallback),
    skillDescription: (entry) =>
      translateSkillDescription(
        localeStore.locale,
        entry?.description_i18n,
        entry?.description || "",
      ),
    localeStore,
  }
}
