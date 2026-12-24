<template>
  <div class="flex flex-col gap-2" data-test="delete-several-question">
    <p class="m-0">{{ t("sessionDelete.several", { n: labels.length }) }}</p>
    <ul class="m-0 pl-4 max-h-40 overflow-y-auto kt-text-caption text-secondary">
      <li v-for="(label, i) in labels" :key="i" class="break-words">{{ label }}</li>
    </ul>
    <p v-if="running" class="m-0 kt-text-caption" data-test="delete-running">{{ t("sessionDelete.severalRun", { n: running }) }}</p>
    <div class="flex flex-col gap-0.5">
      <label class="inline-flex items-start gap-2 cursor-pointer select-none" data-test="delete-files">
        <input type="checkbox" class="mt-1 shrink-0 w-3.5 h-3.5 rounded border-warm-300 dark:border-warm-600 accent-iolite cursor-pointer" @change="$emit('artifacts', $event.target.checked)" />
        <span>{{ t("sessionDelete.severalFiles") }}</span>
      </label>
      <p class="m-0 pl-5.5 kt-text-caption text-secondary">{{ t("sessionDelete.filesStay") }}</p>
    </div>
  </div>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** The question before several sessions are deleted; `artifacts` tells whether their files go too. */
defineProps({ labels: { type: Array, required: true }, running: { type: Number, default: 0 } })
defineEmits(["artifacts"])
const { t } = useI18n()
</script>
