<template>
  <details class="kt-text-caption text-warm-600 dark:text-warm-300" :open="open">
    <summary class="cursor-pointer select-none text-warm-500 hover:text-warm-700 dark:hover:text-warm-200">{{ t("computer.seat.facts") }}</summary>
    <ul class="m-0 mt-1.5 pl-4 list-disc flex flex-col gap-1">
      <li v-for="fact in facts" :key="fact">{{ fact }}</li>
    </ul>
  </details>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** What to know about one place before using it, folded away. */
defineProps({ facts: { type: Array, required: true }, open: { type: Boolean, default: false } })

const { t } = useI18n()
</script>
