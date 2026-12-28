<template>
  <SettingsGroup data-place="image-context">
    <SettingsRow :title="t('settings.imageContext.title')">
      <NumberInput v-if="ready" v-model="count" :min="1" :max="Number.MAX_SAFE_INTEGER" :precision="0" :disabled="busy" :aria-label="t('settings.imageContext.title')" data-test="image-context-count" @change="save" />
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import { onMounted, ref } from "vue"
import { ElMessage } from "element-plus"

import NumberInput from "@/design/form/NumberInput.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { onShownAgain } from "@/design/settings/useSectionLoad"
import { settingsAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** How many pictures of a conversation a Codex model gets again. */
const FILE = "image-context"
const USUAL = 50

const { t } = useI18n()
const count = ref()
const ready = ref(false)
const busy = ref(false)
let stored

async function read() {
  const file = await settingsAPI.readConfigFile(FILE)
  return file.content.trim() ? JSON.parse(file.content).count : USUAL
}

async function load() {
  try {
    count.value = stored = await read()
    ready.value = true
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  }
}

/** Keep the number as soon as it is changed; one that is refused, or an emptied field, goes back to what is stored. */
async function save(chosen) {
  if (busy.value || chosen === stored) return
  if (!Number.isSafeInteger(chosen) || chosen < 1) {
    count.value = stored
    return
  }
  busy.value = true
  try {
    await settingsAPI.writeConfigFile(FILE, JSON.stringify({ count: chosen }))
    stored = chosen
    ElMessage.success(t("common.status.done"))
  } catch (err) {
    count.value = stored
    ElMessage.error(apiErrorDetail(err))
  } finally {
    busy.value = false
  }
}

/** Take a number somebody else set, unless one is being typed here. */
async function follow() {
  const untouched = () => ready.value && !busy.value && count.value === stored
  if (!untouched()) return
  const now = await read().catch(() => stored)
  if (untouched()) count.value = stored = now
}

onMounted(load)
onShownAgain(load)
useServerChanged(["settings"], follow)
</script>
