<template>
  <span>{{ t("gems.wake.because", { why: why.map((one) => whyText(one, t)).join(t("gems.diary.and")) }) }}</span>
</template>

<script setup>
import { whyText } from "@/features/gems/model/diary"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/gemsTexts"

/** Why a Gem woke up, for the chat with it. */
defineProps({ why: { type: Array, required: true } })
const { t } = useI18n()
</script>
