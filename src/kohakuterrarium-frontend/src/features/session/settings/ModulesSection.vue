<template>
  <SectionShell :title="t('settings.section.modules')" :hint="t('settings.modules.sessionHint')" bare>
    <template #aside><CreaturePicker v-model="target" /></template>
    <ModuleSettings v-if="target" :key="`${sessionId}:${target}`" :session-id="sessionId" :creature-id="target" :home="home" />
  </SectionShell>
</template>

<script setup>
import { computed } from "vue"

import ModuleSettings from "@/features/settings/modules/ModuleSettings.vue"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import CreaturePicker from "@/features/session/settings/CreaturePicker.vue"
import SectionShell from "@/features/session/settings/SectionShell.vue"
import { useSectionTarget } from "@/features/session/settings/useSectionTarget"
import { useI18n } from "@/platform/i18n/i18n"

const { t } = useI18n()
const session = useSessionV2()
const target = useSectionTarget(session)
const home = computed(() => {
  const { creatures = [], home_node: node } = session.instance.value || {}
  const creature = creatures.find((one) => [one.name, one.creature_id].includes(target.value))
  return creature?.home_node || node || "_host"
})
const sessionId = computed(() => session.sessionId.value)
</script>
