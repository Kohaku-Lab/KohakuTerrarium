<template>
  <SettingsGroup v-if="known" data-place="downloads" :title="t('settings.downloads.title')">
    <SettingsRow :title="t('settings.downloads.kind')" :hint="t(`settings.downloads.${kind}.hint`)">
      <Segments :model-value="kind" :options="options" :label="t('settings.downloads.kind')" :disabled="busy" test-id="download-kind" @update:model-value="(value) => save({ kind: value })" />
      <template v-if="above || now" #detail>
        <p v-if="above" class="mt-1 kt-text-caption text-warm-500 break-all" data-test="download-above">{{ t("settings.downloads.above", { value: above }) }}</p>
        <p v-if="now" class="mt-1 kt-text-caption text-warm-500" data-test="download-now">{{ t("settings.downloads.now", { list: now }) }}</p>
      </template>
    </SettingsRow>
    <SettingsRow :title="t('settings.downloads.own')" :hint="t('settings.downloads.own.hint')">
      <template #detail>
        <el-input v-model="own" type="textarea" :autosize="{ minRows: 1, maxRows: 6 }" class="mt-2 font-mono" :input-style="{ fontVariantLigatures: 'none' }" :disabled="busy" :aria-label="t('settings.downloads.own')" placeholder="https://github.com/=https://mirror.example/github/" data-test="download-own" @change="(text) => save({ own: text.split('\n') })" />
      </template>
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"
import { ElMessage } from "element-plus"

import Segments from "@/design/choice/Segments.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { settingsAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** Where KT downloads from: by itself, only the official places, or mirrors first. */
const { t } = useI18n()
const KINDS = ["automatic", "official", "china"]
const kind = ref("automatic")
const own = ref("")
const above = ref("")
const places = ref({})
const known = ref(false)
const busy = ref(false)

const options = computed(() => KINDS.map((id) => ({ id, label: t(`settings.downloads.${id}`) })))
const now = computed(() =>
  Object.entries(places.value)
    .map(([name, host]) => `${t(`settings.downloads.${name}`)} – ${host}`)
    .join(" · "),
)

function show(settings) {
  kind.value = settings.kind
  own.value = Object.entries(settings.own)
    .map(([start, address]) => `${start}=${address}`)
    .join("\n")
  above.value = settings.from_environment
  places.value = settings.now
  known.value = true
}

async function save(values) {
  busy.value = true
  try {
    show(await settingsAPI.saveDownloads(values))
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  } finally {
    busy.value = false
  }
}

async function load() {
  try {
    show(await settingsAPI.getDownloads())
  } catch {
    /* A server without the setting shows none. */
  }
}
onMounted(load)
useServerChanged(["settings"], load)
</script>
