<template>
  <StoredFilesRow v-if="old?.items.length" :title="t('settings.old.row')" :hint="t('settings.old.hint')" :summary="summary" :question="t('settings.old.ask')" :items="items" :busy="busy" @remove="remove" />
</template>

<script setup>
import { computed, onActivated, onMounted, ref } from "vue"
import { ElMessage } from "element-plus"

import { formatBytes } from "@/features/chat/composer/chatAttachments"
import { oldFilesAPI } from "@/features/settings/storage/leftFilesApi"
import StoredFilesRow from "@/features/settings/storage/StoredFilesRow.vue"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { relativeTime } from "@/platform/time/relativeTime"
import "@/platform/i18n/settingsTexts"

/** The older files of sessions that go on in a new one, and their deletion. Shown only when there are any. */
const { t, locale } = useI18n()
const old = ref(null)
const busy = ref(false)

const summary = computed(() => t("settings.old.sessions", { n: old.value.items.length, size: formatBytes(old.value.bytes) }))
const items = computed(() => old.value.items.map((item) => ({ id: item.id, name: item.name, title: item.title, lines: [lineOf(item)] })))

function lineOf(item) {
  const age = relativeTime(item.last_active, locale.value)
  return [t("settings.old.file", { size: formatBytes(item.bytes) }), age && t("settings.old.used", { age })].filter(Boolean).join(" · ")
}

async function remove(chosen) {
  busy.value = true
  try {
    old.value = await oldFilesAPI.remove(chosen.map((item) => item.id))
    const lines = ["in_use", "changed", "damaged"].map((reason) => [reason, old.value.kept.filter((one) => one.reason === reason).length])
    const message = lines
      .filter(([, n]) => n)
      .map(([reason, n]) => t(`settings.old.kept.${reason}`, { n }))
      .join(" ")
    if (message) ElMessage.warning({ message, duration: 8000 })
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  } finally {
    busy.value = false
  }
}

async function load() {
  try {
    old.value = await oldFilesAPI.list()
  } catch {
    /* A server without the list shows none. */
  }
}
onMounted(load)
onActivated(load)
</script>
