<template>
  <div class="h-full flex items-center justify-center text-secondary">
    <div class="text-center">
      <div class="i-carbon-cube-view text-4xl mb-3 opacity-50" />
      <div class="kt-text-body">{{ tab ? t("shell.tab.unavailable") : t("shell.tab.none") }}</div>
      <div class="kt-text-caption text-warm-400 mt-1 font-mono">{{ tab?.id ?? "" }}</div>
    </div>
  </div>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** Stands in for a tab whose kind no part of the page draws. */
defineProps({ tab: { type: Object, default: null } })
const { t } = useI18n()
</script>
