<template>
  <div v-if="state" ref="bar" class="kt-backend-banner fixed top-0 inset-x-0 z-50 flex items-center justify-center gap-3 px-3 py-1.5 kt-text-body border-b" :class="state === 'failed' ? 'kt-backend-banner--failed border-coral/40 text-coral' : 'border-amber/40 text-warm-700 dark:text-warm-200'" role="alert" data-test="backend-banner">
    <span class="truncate">{{ state === "restarting" ? t("desktop.backend.restarting") : message || t("desktop.backend.failed") }}</span>
    <span v-if="state === 'failed' && tellsOnly" class="shrink-0" data-banner="elsewhere">{{ t("desktop.backend.failedMain") }}</span>
    <template v-else-if="state === 'failed'">
      <button class="underline shrink-0" data-banner="restart" @click="restartBackend">{{ t("settings.desktop.backendRestart") }}</button>
      <button class="underline shrink-0" data-banner="logs" @click="openLogs">{{ t("settings.desktop.backendLogs") }}</button>
    </template>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue"

import { useTopBar } from "@/design/dom/useTopBar"
import { backendState as state } from "@/features/shell/desktop/backendState"
import { openLogs, restartBackend } from "@/platform/desktop/hostBridge"
import { useI18n } from "@/platform/i18n/i18n"

const BACKEND_EVENT = "kt:desktop-backend-state"
const SHOWN = new Set(["restarting", "failed"])

defineProps({ tellsOnly: { type: Boolean, default: false } })
const { t } = useI18n()
const message = ref("")
const bar = ref(null)
useTopBar(bar)

function onState(event) {
  const next = event.detail?.state
  state.value = SHOWN.has(next) ? next : ""
  message.value = state.value === "failed" ? String(event.detail?.message || "") : ""
}

onMounted(() => window.addEventListener(BACKEND_EVENT, onState))
onBeforeUnmount(() => window.removeEventListener(BACKEND_EVENT, onState))
</script>

<style scoped>
.kt-backend-banner {
  background: color-mix(in srgb, var(--kg-mark-amber) 14%, var(--kg-card));
}
.kt-backend-banner--failed {
  background: color-mix(in srgb, var(--kg-mark-coral) 14%, var(--kg-card));
}
</style>
