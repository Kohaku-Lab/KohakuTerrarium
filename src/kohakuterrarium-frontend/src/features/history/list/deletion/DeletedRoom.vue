<template>
  <button v-if="deleted.count" type="button" class="ml-2 border-0 bg-transparent p-0 font-medium text-iolite dark:text-iolite-light hover:underline disabled:opacity-50 [@media(pointer:coarse)]:min-h-11" :disabled="busy" data-test="deleted-room" @click="end">{{ t("recentlyDeleted.free", { size: formatBytes(deleted.bytes) }) }}</button>
</template>

<script setup>
import { onMounted, ref } from "vue"

import { formatBytes } from "@/features/chat/composer/chatAttachments"
import { endAll } from "@/features/history/list/deletion/recentActions"
import { useRecentlyDeletedStore } from "@/state/sessions/saved/recentlyDeleted"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/deletionTexts"

/** Where a full disk is told: what the deleted sessions that can still come back would free, and their end. */
const { t } = useI18n()
const deleted = useRecentlyDeletedStore()
const busy = ref(false)

async function end() {
  busy.value = true
  await endAll(t)
  busy.value = false
}
onMounted(deleted.load)
</script>
