/** The sections of Settings as entries for `match.js`, found by the same words there and in the search of the shell. */

import { registerBuiltinSettingsSections } from "@/features/settings/builtinSections"
import { openSettingsSection } from "@/features/settings/store/settingsNav"
import { visibleSettingsGroups } from "@/features/settings/store/settingsSectionRegistry"
import { setAppMode } from "@/features/shell/rail/useAppMode"
import { wordsOf } from "@/platform/i18n/i18n"
import "@/platform/i18n/settingsTexts"

/** One section of `group`, in the language of `t`. */
export function sectionEntry(section, group, t, locale) {
  const said = (key, plain) => (key ? t(key) : plain || "")
  return {
    id: `settings:${section.id}`,
    icon: section.icon,
    label: said(section.labelKey, section.label),
    description: said(section.descriptionKey, section.description),
    words: [
      said(group.labelKey, group.label),
      ...(section.keywords || []),
      wordsOf(locale, `settings.words.${section.id}`),
    ].join(" "),
    run: () => {
      setAppMode("terrarium")
      openSettingsSection(section.id)
    },
  }
}

export function sectionEntries(t, locale) {
  registerBuiltinSettingsSections()
  return visibleSettingsGroups().flatMap((group) =>
    group.sections.map((section) => sectionEntry(section, group, t, locale)),
  )
}
