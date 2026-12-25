<template>
  <StoredFilesRow v-if="shown" :title="t('settings.copies.row')" :hint="hint" :summary="summary" :items="items" :busy="busy" @remove="remove" />
</template>

<script setup>
import { computed, onActivated, onMounted, ref } from "vue"
import { ElMessage } from "element-plus"

import { formatBytes } from "@/features/chat/composer/chatAttachments"
import { oldCopiesAPI } from "@/features/settings/storage/leftFilesApi"
import StoredFilesRow from "@/features/settings/storage/StoredFilesRow.vue"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/settingsTexts"

/** Releases of KT kept to go back to, and what this KT no longer uses. Shown only when there are any. */
const { t } = useI18n()
const auth = useAuthStore()
const copies = ref(null)
const busy = ref(false)
// Stays when the last one is deleted, so that nothing else comes under the pointer.
const shown = ref(false)

const hint = computed(() => t(copies.value.items.some((item) => item.kind !== "kept") ? "settings.copies.hint" : "settings.copies.keptHint"))
const summary = computed(() => (copies.value.items.length ? formatBytes(copies.value.bytes) : t("settings.left.none")))
const items = computed(() => copies.value.items.map((item) => ({ id: item.id, name: item.path, title: t(`settings.copies.${item.kind}`, { version: item.version }), lines: [[formatBytes(item.bytes)]] })))

async function remove(chosen) {
  busy.value = true
  try {
    copies.value = await oldCopiesAPI.remove(chosen.map((item) => item.id))
    if (copies.value.kept.length) ElMessage.warning(t("settings.left.kept"))
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  } finally {
    busy.value = false
  }
}

async function load() {
  if (!auth.mayChangeHost) return
  try {
    copies.value = await oldCopiesAPI.list()
    shown.value = copies.value.items.length > 0
  } catch {
    /* A server that keeps no such copies has no list. */
  }
}
onMounted(load)
onActivated(load)
</script>
