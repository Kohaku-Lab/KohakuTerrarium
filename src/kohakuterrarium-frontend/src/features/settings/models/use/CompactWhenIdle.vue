<template>
  <SettingsRow v-if="known" :title="t('compactIdle.title')" :hint="t('compactIdle.hint')" data-place="compact-idle">
    <div class="flex items-center gap-3">
      <template v-if="tokens">
        <span class="kt-text-caption text-warm-500">{{ t("compactIdle.from") }}</span>
        <NumberInput v-model="tokens" :min="1" :step="10000" :precision="0" :disabled="busy" :aria-label="t('compactIdle.from')" data-test="compact-idle-tokens" @change="save" />
      </template>
      <el-switch :model-value="stored > 0" :disabled="busy" :aria-label="t('compactIdle.title')" data-test="compact-idle" @change="save($event ? standard : 0)" />
    </div>
  </SettingsRow>
</template>

<script setup>
import { onMounted, ref } from "vue"
import { ElMessage } from "element-plus"

import NumberInput from "@/design/form/NumberInput.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { settingsAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** Whether idle conversations are compacted before the cache of their model runs out, and from how many tokens on. */
const emit = defineEmits(["settled"]) // it is known whether the row is there
const { t } = useI18n()
const tokens = ref(0)
const stored = ref(0)
const standard = ref(0)
const known = ref(false)
const busy = ref(false)

function show(setting) {
  tokens.value = stored.value = setting.tokens
  standard.value = setting.default
  known.value = true
}

async function save(value) {
  // An emptied field is no answer; the switch turns it off.
  if (!Number.isInteger(value)) {
    tokens.value = stored.value
    return
  }
  busy.value = true
  try {
    show(await settingsAPI.saveCompactIdle(value))
  } catch (err) {
    tokens.value = stored.value
    ElMessage.error(apiErrorDetail(err))
  } finally {
    busy.value = false
  }
}

async function load() {
  try {
    show(await settingsAPI.getCompactIdle())
  } catch {
    /* A server without the setting shows none. */
  }
}
onMounted(async () => {
  await load()
  emit("settled")
})
useServerChanged(["settings"], load)
</script>
