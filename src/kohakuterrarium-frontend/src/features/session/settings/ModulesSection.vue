<template>
  <SectionShell :title="t('settings.section.modules')" :hint="t('settings.modules.sessionHint')">
    <template #aside><CreaturePicker v-model="target" /></template>
    <ModuleSettings v-if="target" :key="`${sessionId}:${target}`" :session-id="sessionId" :creature-id="target" />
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
const sessionId = computed(() => session.sessionId.value)
</script>
