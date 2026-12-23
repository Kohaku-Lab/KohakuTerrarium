<template>
  <SettingsLayout :groups="groups" :model-value="section" data-test="v2-settings" @update:model-value="setSection">
    <component :is="SECTION_COMPONENTS[section]" :key="section" />
  </SettingsLayout>
</template>

<script setup>
import { computed, watch } from "vue"

import { SETTINGS_GROUPS } from "@/features/session/model/settings/settingsModel"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/features/session/model/v2Strings"
import CostSection from "@/features/session/settings/CostSection.vue"
import EnvSection from "@/features/session/settings/EnvSection.vue"
import ExtensionsSection from "@/features/session/settings/ExtensionsSection.vue"
import ModulesSection from "@/features/session/settings/ModulesSection.vue"
import ModelSection from "@/features/session/settings/ModelSection.vue"
import TriggersSection from "@/features/session/settings/TriggersSection.vue"
import WorkspaceSection from "@/features/session/settings/WorkspaceSection.vue"
import SettingsLayout from "@/features/settings/layout/SettingsLayout.vue"
import { useAccessStore } from "@/platform/hosts/access"
import { useI18n } from "@/platform/i18n/i18n"
import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"

/**
 * The session's Settings tab: the same grouped, searchable section list as the global Settings
 * page, with one section's form beside it. Phones list the sections and open one as its own page.
 */
const SECTION_COMPONENTS = {
  model: ModelSection,
  modules: ModulesSection,
  env: EnvSection,
  triggers: TriggersSection,
  cost: CostSection,
  workspace: WorkspaceSection,
  extensions: ExtensionsSection,
}
const KEY = "kt.v2.settings.section"

const t = useV2T()
const access = useAccessStore()
const { t: sharedT } = useI18n()
const sectionTitle = (id) => (id === "modules" ? sharedT("settings.section.modules") : t(`set.${id}.title`))

const groups = computed(() =>
  SETTINGS_GROUPS.map((group) => ({
    id: group.id,
    label: t(group.labelKey),
    sections: group.sections.filter(({ id }) => access.isOpen(id)).map((section) => ({ ...section, label: sectionTitle(section.id) })),
  })),
)

const asked = useSessionV2().settingsSection
const stored = asked.value || readLocalPref(KEY)
asked.value = SECTION_COMPONENTS[stored] ? stored : "model"
const section = computed(() => (access.isOpen(asked.value) ? asked.value : "model"))
const setSection = (id) => (asked.value = id)
watch(asked, (id) => writeLocalPref(KEY, id))
</script>
