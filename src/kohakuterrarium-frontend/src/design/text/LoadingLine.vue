<template>
  <p class="kt-late m-0 kt-text-body text-warm-500" role="status" data-test="loading-line">{{ text || t("common.loading") }}</p>
</template>

<script setup>
import { useSharedT } from "@/platform/i18n/sharedT"

/** Stands where something loads that takes a moment; what comes at once is there before it. */
defineProps({ text: { type: String, default: "" } })

const { t } = useSharedT()
</script>
