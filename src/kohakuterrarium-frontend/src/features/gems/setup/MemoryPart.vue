<template>
  <SettingsGroup data-test="gem-memory">
    <SettingsRow :title="t('gems.setup.remembers')" :hint="t('gems.setup.remembersHint')" :status="needs" inline>
      <el-switch v-model="draft.settings.remembers" :aria-label="t('gems.setup.remembers')" data-test="gem-remembers" />
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import { computed } from "vue"

import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/** Whether a Gems remembers earlier things, and the package that is still to come for it. */
const props = defineProps({
  // "ready", "missing" or "old": how far that package is.
  memory: { type: String, required: true },
})
const draft = defineModel("draft", { type: Object, required: true })
const { t } = useI18n()
const auth = useAuthStore()
const needs = computed(() => {
  if (!draft.value.settings.remembers || props.memory === "ready") return ""
  if (props.memory === "old") return t("gems.setup.remembersOld")
  return t(auth.mayChangeHost ? "gems.setup.remembersInstalls" : "gems.setup.remembersAdmin")
})
</script>
