<template>
  <span class="shrink-0 max-w-full truncate kt-text-micro px-1.5 rounded bg-warm-500/10 text-warm-600 dark:text-warm-300" :title="t('machine.copy.hint', { machine })" data-test="kept-from">{{ t("machine.copy.chip", { machine }) }}</span>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** Marks a saved session that holds what a machine did alone while another one had the session. */
defineProps({ machine: { type: String, required: true } })

const { t } = useI18n()
</script>
