import { computed } from "vue"

import { useLocaleStore } from "@/stores/locale"
import { messages } from "@/utils/i18n/locales"

const panelLabelKeys = {
  chat: "layout.panel.chat",
  "status-dashboard": "layout.panel.overview",
  "file-tree": "layout.panel.fileTree",
  "monaco-editor": "layout.panel.editor",
  "editor-status": "layout.panel.editorStatus",
  files: "layout.panel.files",
  activity: "layout.panel.jobs",
  settings: "layout.panel.settings",
  state: "layout.panel.creatureState",
  creatures: "layout.panel.creatures",
  graph: "layout.panel.graph",
  canvas: "layout.panel.canvas",
  debug: "layout.panel.debug",
  terminal: "layout.panel.terminal",
  "status-tab": "layout.panel.statusDashboard",
  modules: "layout.panel.modules",
  drives: "layout.panel.drives",
}

const panelDescriptionKeys = {
  chat: "layout.panelDesc.chat",
  "status-dashboard": "layout.panelDesc.overview",
  "status-tab": "layout.panelDesc.status",
  "monaco-editor": "layout.panelDesc.editor",
  files: "layout.panelDesc.files",
  activity: "layout.panelDesc.jobs",
  settings: "layout.panelDesc.settings",
  state: "layout.panelDesc.creatureState",
  creatures: "layout.panelDesc.creatures",
  graph: "layout.panelDesc.graph",
  canvas: "layout.panelDesc.canvas",
  debug: "layout.panelDesc.debug",
  terminal: "layout.panelDesc.terminal",
  modules: "layout.panelDesc.modules",
  drives: "layout.panelDesc.drives",
}

const presetLabelKeys = {
  "chat-focus": "layout.preset.chatFocus",
  workspace: "layout.preset.workspace",
  "multi-creature": "layout.preset.multiCreature",
  team: "layout.preset.team",
  canvas: "layout.preset.canvas",
  debug: "layout.preset.debug",
  settings: "layout.preset.settings",
  "chat-terminal": "layout.preset.chatTerminal",
}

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

export function translatePanelLabel(locale, panelId, fallback = panelId) {
  const key = panelLabelKeys[panelId]
  if (!key) return fallback
  const message = resolveMessage(locale, key)
  if (message == null) return fallback
  return typeof message === "function" ? message({ panelId }) : message
}

export function translatePanelDescription(locale, panelId, fallback = "") {
  const key = panelDescriptionKeys[panelId]
  if (!key) return fallback
  const message = resolveMessage(locale, key)
  if (message == null) return fallback
  return typeof message === "function" ? message({ panelId }) : message
}

export function translatePresetLabel(locale, presetId, fallback = presetId) {
  const key = presetLabelKeys[presetId]
  if (!key) return fallback
  const message = resolveMessage(locale, key)
  if (message == null) return fallback
  return typeof message === "function" ? message({ presetId }) : message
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
    panelLabel: (panelId, fallback = panelId) =>
      translatePanelLabel(localeStore.locale, panelId, fallback),
    panelDescription: (panelId, fallback = "") =>
      translatePanelDescription(localeStore.locale, panelId, fallback),
    presetLabel: (presetId, fallback = presetId) =>
      translatePresetLabel(localeStore.locale, presetId, fallback),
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
