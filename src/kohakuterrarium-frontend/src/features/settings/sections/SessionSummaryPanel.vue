<template>
  <SettingsGroup data-place="session-summary" :title="t('settings.sessionSummary.title')" :description="t('settings.sessionSummary.hint')" data-test="session-summary-settings">
    <div v-if="override" class="px-4 py-3 kt-text-caption bg-amber/10 text-amber-shadow dark:text-amber-light" data-test="session-summary-override">{{ t("settings.sessionSummary.override", { value: override }) }}</div>
    <SettingsRow :title="t('settings.sessionSummary.source')">
      <el-select v-model="form.source" class="!w-72 max-lg:!w-56 !max-w-full" :aria-label="t('settings.sessionSummary.source')" data-test="session-summary-source" @change="save">
        <el-option v-for="s in sources" :key="s" :value="s" :label="t(`settings.sessionSummary.source.${s}`)" />
      </el-select>
    </SettingsRow>
    <SettingsRow :title="t('settings.sessionSummary.every')">
      <el-input-number v-model="form.every_n_turns" :min="1" :max="100" :aria-label="t('settings.sessionSummary.every')" data-test="session-summary-every" @change="save" />
    </SettingsRow>
    <SettingsRow :title="t('settings.sessionSummary.model')" :hint="t('settings.sessionSummary.modelHint')">
      <el-input v-model="form.model" class="!w-72 max-lg:!w-56 !max-w-full" placeholder="provider/model" clearable :aria-label="t('settings.sessionSummary.model')" data-test="session-summary-model" @change="save" />
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import { onMounted, reactive, ref } from "vue"
import { ElMessage } from "element-plus"

import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { settingsAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/**
 * Global session-summary settings: who writes the one-line summaries, how
 * often they refresh, and an optional model that replaces each session's own.
 */
const { t } = useI18n()
const form = reactive({ source: "llm", every_n_turns: 5, model: "" })
const sources = ref(["llm", "compaction", "heuristic", "off"])
const override = ref(null)

// The settings as the server has them, as far as this page knows.
let stored = { ...form }

/** Show what the server has; a field that is no longer as in `seen` is being changed and stays. */
function apply(data, seen = stored) {
  if (!data) return
  stored = { source: data.source, every_n_turns: data.every_n_turns, model: data.model || "" }
  for (const field of Object.keys(stored)) if (form[field] === seen[field]) form[field] = stored[field]
  if (Array.isArray(data.sources)) sources.value = data.sources
  override.value = data.source_override || null
}

async function save() {
  const sent = { ...form }
  try {
    apply(await settingsAPI.saveSessionSummary({ ...sent, model: sent.model || "" }), sent)
    ElMessage.success(t("settings.sessionSummary.saved"))
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail || err?.message || String(err))
  }
}

async function load() {
  try {
    apply(await settingsAPI.getSessionSummary())
  } catch {
    /* defaults stay shown */
  }
}
onMounted(load)
useServerChanged(["settings"], load)
</script>
