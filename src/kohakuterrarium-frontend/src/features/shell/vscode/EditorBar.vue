<template>
  <div v-if="text" ref="bar" class="kt-editor-bar kt-tap fixed top-0 inset-x-0 z-40 flex items-center gap-2 pl-3 pr-1.5 py-1 text-xs border-b border-amber/40 text-warm-800 dark:text-warm-100" role="status" data-test="editor-bar">
    <span class="flex-1 min-w-0 break-words">{{ text }}</span>
    <button v-if="awayNotice" type="button" class="shrink-0 h-6 px-2 rounded-md font-medium hover:bg-amber/15" data-test="editor-bar-start" @click="startBeside">{{ t("vscode.away.start") }}</button>
    <button type="button" class="shrink-0 inline-flex items-center justify-center w-6 h-6 rounded-md hover:bg-amber/15" :title="t('common.close')" :aria-label="t('common.close')" data-test="editor-bar-close" @click="close"><span class="i-carbon-close" /></button>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import { useTopBar } from "@/features/shell/macro/useTopBar"
import { awayNotice, dismissAway, startBeside } from "@/platform/desktop/vscode/away"
import { dismissVersions, versionNotice } from "@/platform/desktop/vscode/versions"
import { useI18n } from "@/platform/i18n/i18n"

/** One line at the top of the page inside VS Code: KT runs on another computer, or it and the page do not fit together. */
const { t } = useI18n()
const bar = ref(null)
useTopBar(bar)

const text = computed(() => {
  if (awayNotice.value) return t("vscode.away")
  const notice = versionNotice.value
  return notice ? t(`vscode.update.${notice.update}`, { version: notice.version || "?" }) : ""
})
const close = () => (awayNotice.value ? dismissAway() : dismissVersions())
</script>

<style scoped>
.kt-editor-bar {
  background: color-mix(in srgb, var(--kg-mark-amber) 14%, var(--kg-card));
}
</style>
