<template>
  <div class="flex flex-col gap-1">
    <button type="button" class="kt-v2-edge kt-v2-panel w-full min-h-11 px-3 py-2 rounded-lg border flex items-center gap-2.5 text-left kt-text-body" :class="picked ? 'border-iolite text-iolite dark:text-iolite-light' : 'text-warm-700 dark:text-warm-200 hover:border-iolite/50'" :aria-pressed="picked" :disabled="disabled" data-test="new-practice" @click="$emit('pick', practice)">
      <span :class="picked ? 'i-carbon-checkmark' : 'i-carbon-education'" class="shrink-0" aria-hidden="true" />
      <span class="min-w-0"
        ><span class="block font-medium">{{ t("lab.new.practice") }}</span
        ><span class="block kt-text-caption leading-5 text-warm-500">{{ t("lab.new.practiceHint") }}</span></span
      >
    </button>
  </div>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** The folder for who only wants to try: `practice`, named as what it is. */
defineProps({ practice: { type: String, required: true }, picked: { type: Boolean, default: false }, disabled: { type: Boolean, default: false } })
defineEmits(["pick"])

const { t } = useI18n()
</script>
