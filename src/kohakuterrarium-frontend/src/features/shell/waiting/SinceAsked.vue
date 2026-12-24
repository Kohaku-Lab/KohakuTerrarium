<template>
  <span class="flex items-start gap-1.5 kt-text-body text-warm-700 dark:text-warm-200" data-test="waiting-now">
    <span class="shrink-0 mt-[3px]" :class="now.in ? 'i-carbon-checkmark text-sage' : 'i-carbon-unlink text-warm-500'" /><span class="min-w-0 break-words">{{ now.in ? t("question.nowIn", { branch: now.in }) : t("question.nowGone", { name: now.gone }) }}</span>
  </span>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** What became of handed-in work since it was asked about: `now` is `{in: branch}` or `{gone: name}`. */
defineProps({ now: { type: Object, required: true } })
const { t } = useI18n()
</script>
