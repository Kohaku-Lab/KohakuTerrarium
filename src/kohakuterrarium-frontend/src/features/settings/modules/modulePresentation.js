import { webSearchPresentation } from "./searchPresentation"
import { messages } from "@/platform/i18n/locales"

/** What is said of a value that cannot be used, by the code the server gives. */
const UNAVAILABLE = {
  deepseek_key: "settings.moduleForm.deepseekUnavailable",
  codex_login: "settings.moduleForm.codexUnavailable",
}

function translated(t, key, fallback) {
  const value = t(key)
  return value === key ? fallback : value
}

/** Where the words for a module are; a sub-agent of a project or a plugin has only its own. */
function wordsKey(module) {
  const strange = module.type === "subagent" && module.origin?.kind !== "builtin"
  return `settings.moduleInfo.${strange ? "own" : module.type}.${module.name}`
}

/** What a module does; `describe` finds the words of its package for the reader's language. */
export function moduleDescription(module, t, describe) {
  return translated(t, wordsKey(module), describe(module))
}

/** What a search looks through: the name, and the description in every loaded language. */
export function moduleSearchText(module) {
  const key = wordsKey(module)
  const group = `settings.moduleGroup.${module.group}`
  const said = Object.values(module.description_i18n || {})
  return [
    module.name,
    module.description,
    ...said,
    module.group,
    ...Object.values(messages).flatMap((words) => [
      words[key],
      words[`${group}.label`],
      words[`${group}.doc`],
      words[`${key}.part`],
    ]),
  ]
    .filter(Boolean)
    .join(" ")
}

/** What the package of a module says of an option in the reader's language. */
function packageWords(spec, locale) {
  const { en, [locale]: own } = spec.i18n || {}
  return { ...en, ...own, labels: { ...en?.labels, ...own?.labels } }
}

export function modulePresentation(module, values, t, locale) {
  const prefix = `settings.moduleInfo.${module.type}.${module.name}`
  const known = translated(t, prefix, null) !== null
  const reason = (message, why) => {
    const text = why && UNAVAILABLE[why.code]
    if (!text) return message
    const said = t(text, { command: why.command })
    return why.folder ? `${said}\n${t("hosts.ownHome")}` : said
  }
  const fields = Object.fromEntries(
    Object.entries(module.schema || {}).map(([key, rawSpec]) => {
      const spec = rawSpec || {}
      const own = packageWords(spec, locale)
      const fieldText = (part, fallback) => {
        if (own[part] || !known) return own[part] || fallback
        return translated(
          t,
          `${prefix}.${key}.${part}`,
          translated(t, `settings.moduleField.${key}.${part}`, fallback),
        )
      }
      const valueText = (value) => {
        const fallback = own.labels[value] || spec.labels?.[value] || value
        if (own.labels[value] || !known) return fallback
        return translated(
          t,
          `${prefix}.${key}.value.${value}`,
          translated(t, `settings.moduleValue.${value}`, fallback),
        )
      }
      return [
        key,
        {
          label: fieldText("label", spec.label),
          doc: fieldText("doc", spec.doc || spec.description),
          hint: spec.hint,
          placeholder: fieldText("placeholder", spec.placeholder),
          labels: Object.fromEntries((spec.values || []).map((value) => [value, valueText(value)])),
          disabledValues: Object.fromEntries(
            Object.entries(spec.disabled_values || {}).map(([value, message]) => [
              value,
              known ? reason(message, spec.disabled_reasons?.[value]) : message,
            ]),
          ),
        },
      ]
    }),
  )
  const search =
    module.type === "tool" && module.name === "web_search" ? webSearchPresentation(values, t) : {}
  for (const [key, field] of Object.entries(search.fields || {})) {
    fields[key] = { ...fields[key], ...field, doc: field.hint || fields[key]?.doc }
  }
  return {
    ...search,
    empty: t("settings.moduleForm.empty"),
    listPlaceholder: t("settings.moduleForm.listPlaceholder"),
    invalidJson: t("settings.moduleForm.invalidJson"),
    saveError: t("settings.moduleForm.saveError"),
    autoSave: t("settings.search.autoSave"),
    saving: t("settings.search.saving"),
    saved: t("settings.search.saved"),
    unavailable: t("settings.search.unavailable"),
    fields,
  }
}
