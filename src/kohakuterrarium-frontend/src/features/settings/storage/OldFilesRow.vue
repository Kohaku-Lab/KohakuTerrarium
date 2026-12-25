<template>
  <StoredFilesRow v-if="shown" :title="t('settings.old.row')" :hint="t('settings.old.hint')" :summary="summary" :ask="t('settings.old.ask')" :items="items" :busy="busy" @remove="remove" />
</template>

<script setup>
import { computed, onActivated, onMounted, ref } from "vue"
import { ElMessage } from "element-plus"

import { formatBytes } from "@/features/chat/composer/chatAttachments"
import { oldFilesAPI } from "@/features/settings/storage/leftFilesApi"
import { calledOf } from "@/features/settings/storage/calledOf"
import StoredFilesRow from "@/features/settings/storage/StoredFilesRow.vue"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { relativeTime } from "@/platform/time/relativeTime"
import "@/platform/i18n/settingsTexts"

/** The older files of sessions that go on in a new one, and their deletion. Shown only when there are any. */
const emit = defineEmits(["deleted"])
const { t, locale } = useI18n()
const old = ref(null)
const busy = ref(false)
// Stays when the last one is deleted, so that nothing else comes under the pointer.
const shown = ref(false)

const summary = computed(() => {
  const n = old.value.items.length
  return n ? t("settings.old.sessions", { n, size: formatBytes(old.value.bytes) }) : t("settings.left.none")
})
const items = computed(() => old.value.items.map((item) => ({ id: item.id, name: item.name, title: calledOf(item, item.last_active, locale.value), lines: [partsOf(item)] })))

function partsOf(item) {
  const age = relativeTime(item.last_active, locale.value)
  return [t("settings.old.file", { size: formatBytes(item.bytes) }), age && t("settings.old.used", { age })].filter(Boolean)
}

async function remove(chosen) {
  busy.value = true
  try {
    old.value = await oldFilesAPI.remove(chosen.map((item) => item.id))
    emit("deleted")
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
    shown.value = old.value.items.length > 0
  } catch {
    /* A server without the list shows none. */
  }
}
onMounted(load)
onActivated(load)
</script>
