<template>
  <SettingsGroup data-place="logs" v-if="known" :title="t('settings.logs.title')">
    <SettingsRow :title="t('settings.logs.keep')" :hint="t('settings.logs.hint')" :status="days ? '' : t('settings.logs.all')">
      <NumberInput v-model="days" :min="0" :max="100000" :precision="0" :disabled="busy" :aria-label="t('settings.logs.keep')" data-test="log-days" @change="save" />
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import { onMounted, ref } from "vue"
import { ElMessage } from "element-plus"

import NumberInput from "@/design/form/NumberInput.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { settingsAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** After how many days KT deletes its own log files. */
const { t } = useI18n()
const days = ref(0)
const known = ref(false)
const busy = ref(false)
let stored = 0

function show(settings) {
  days.value = stored = settings.keep_days
  known.value = true
}

async function save(value) {
  // An emptied field is no answer; 0 is one, and has to be typed.
  if (!Number.isInteger(value)) {
    days.value = stored
    return
  }
  busy.value = true
  try {
    show(await settingsAPI.saveLogs({ keep_days: value }))
  } catch (err) {
    days.value = stored
    ElMessage.error(apiErrorDetail(err))
  } finally {
    busy.value = false
  }
}

async function load() {
  try {
    show(await settingsAPI.getLogs())
  } catch {
    /* A server without the setting shows none. */
  }
}
onMounted(load)
useServerChanged(["settings"], load)
</script>
