<template>
  <StoredFilesRow v-if="shown" :title="t('settings.buds.row')" :hint="t('settings.buds.hint')" :summary="summary" :ask="ask" :items="items" :busy="busy" @remove="remove" />
</template>

<script setup>
import { computed, onActivated, onMounted, ref } from "vue"
import { ElMessage } from "element-plus"

import { formatBytes } from "@/features/chat/composer/chatAttachments"
import { budCopiesAPI } from "@/features/settings/storage/leftFilesApi"
import StoredFilesRow from "@/features/settings/storage/StoredFilesRow.vue"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { sentences } from "@/platform/i18n/sentences"
import { relativeTime } from "@/platform/time/relativeTime"
import "@/platform/i18n/settingsTexts"

/** The copies of Git projects that buds work in: all are counted, those in no open session may go. */
const { t, locale } = useI18n()
const copies = ref(null)
const busy = ref(false)
// Stays when the last one is deleted, so that nothing else comes under the pointer.
const shown = ref(false)

const summary = computed(() => (copies.value.count ? t("settings.buds.copies", { n: copies.value.count, size: formatBytes(copies.value.bytes) }) : t("settings.left.none")))
const ask = computed(() => sentences(t("settings.buds.ask"), copies.value.items.some((item) => item.session) && t("settings.buds.askSaved")))
const items = computed(() => copies.value.items.map((item) => ({ id: item.id, name: item.path, title: `${item.project} · ${item.name}`, lines: linesOf(item) })))

function linesOf(item) {
  const age = relativeTime((item.made || NaN) * 1000, locale.value)
  const saved = item.session && t(item.title ? "settings.buds.of" : "settings.buds.ofSaved", { title: item.title })
  return [[formatBytes(item.bytes), item.branch, age].filter(Boolean), saved && [saved, t("settings.buds.newOne")]].filter(Boolean)
}

async function remove(chosen) {
  busy.value = true
  try {
    copies.value = await budCopiesAPI.remove(chosen.map((item) => item.id))
    const n = copies.value.kept.length
    if (n) ElMessage.warning({ message: t("settings.buds.kept", { n }), duration: 8000 })
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  } finally {
    busy.value = false
  }
}

async function load() {
  try {
    copies.value = await budCopiesAPI.list()
    shown.value ||= copies.value.count > 0
  } catch {
    /* A server without the list shows none. */
  }
}
onMounted(load)
onActivated(load)
</script>
