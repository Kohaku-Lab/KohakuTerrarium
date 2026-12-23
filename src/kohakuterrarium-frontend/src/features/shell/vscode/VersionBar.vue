<template>
  <div v-if="versionNotice" ref="bar" class="kt-version-bar kt-tap fixed top-0 inset-x-0 z-40 flex items-center gap-2 pl-3 pr-1.5 py-1 text-xs border-b border-amber/40 text-warm-800 dark:text-warm-100" role="status" data-test="version-bar">
    <span class="flex-1 min-w-0 break-words">{{ t(`vscode.update.${versionNotice.update}`, { version: versionNotice.version || "?" }) }}</span>
    <button type="button" class="shrink-0 inline-flex items-center justify-center w-6 h-6 rounded-md hover:bg-amber/15" :title="t('common.close')" :aria-label="t('common.close')" data-test="version-bar-close" @click="dismissVersions"><span class="i-carbon-close" /></button>
  </div>
</template>

<script setup>
import { ref } from "vue"

import { useTopBar } from "@/features/shell/macro/useTopBar"
import { dismissVersions, versionNotice } from "@/platform/desktop/vscode/versions"
import { useI18n } from "@/platform/i18n/i18n"

/** Says what to update when the page of the extension and the KT it shows do not fit together. */
const { t } = useI18n()
const bar = ref(null)
useTopBar(bar)
</script>

<style scoped>
.kt-version-bar {
  background: color-mix(in srgb, var(--kg-mark-amber) 14%, var(--kg-card));
}
</style>
