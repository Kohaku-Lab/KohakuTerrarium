<template>
  <div v-if="text" ref="bar" class="kt-editor-bar kt-tap fixed top-0 inset-x-0 z-40 flex items-center gap-2 pl-3 pr-1.5 py-1 kt-text-body border-b border-amber/40 text-warm-800 dark:text-warm-100" role="status" data-test="editor-bar">
    <span class="flex-1 min-w-0 break-words">{{ text }}</span>
    <button v-if="offersStart" type="button" class="shrink-0 h-6 px-2 rounded-md font-medium hover:bg-amber/15" data-test="editor-bar-start" @click="startBeside">{{ t("vscode.away.start") }}</button>
    <button type="button" class="shrink-0 inline-flex items-center justify-center w-6 h-6 rounded-md hover:bg-amber/15" :title="t('common.close')" :aria-label="t('common.close')" data-test="editor-bar-close" @click="close"><span class="i-carbon-close" /></button>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import { useTopBar } from "@/features/shell/macro/useTopBar"
import { appNotice, dismissApp } from "@/platform/desktop/vscode/app"
import { awayNotice, dismissAway, startBeside } from "@/platform/desktop/vscode/away"
import { dismissVersions, versionNotice } from "@/platform/desktop/vscode/versions"
import { useI18n } from "@/platform/i18n/i18n"
import { serverSilent } from "@/platform/ws/serverSilent"

/** One line at the top of the page inside VS Code: KT is the one of the desktop app or runs on another computer, or it and the page do not fit together. */
const { t } = useI18n()
const bar = ref(null)
useTopBar(bar)

/** What to say first, with the function that closes it. */
const line = computed(() => {
  if (appNotice.value === "gone") return { text: t("vscode.app.gone"), close: dismissApp }
  // Its bar stands at the same place.
  if (serverSilent.value) return null
  if (awayNotice.value) return { text: t("vscode.away"), close: dismissAway }
  const notice = versionNotice.value
  if (notice) return { text: t(`vscode.update.${notice.update}`, { version: notice.version || "?" }), close: dismissVersions }
  return appNotice.value ? { text: t("vscode.app.runs"), close: dismissApp } : null
})
const text = computed(() => line.value?.text)
const offersStart = computed(() => appNotice.value === "gone" || awayNotice.value)
const close = () => line.value?.close()
</script>

<style scoped>
.kt-editor-bar {
  background: color-mix(in srgb, var(--kg-mark-amber) 14%, var(--kg-card));
}
</style>
