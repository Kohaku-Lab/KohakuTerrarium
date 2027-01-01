<template>
  <span v-if="names" class="flex items-start gap-1.5 kt-text-caption text-coral" data-test="studio-lacks"
    ><span class="i-carbon-warning mt-0.5 shrink-0" aria-hidden="true" /><span class="min-w-0 [overflow-wrap:anywhere]">{{ t("studioDelete.lacks", { names }) }}</span></span
  >
</template>

<script setup>
import { computed } from "vue"

import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/deletionTexts"

/** What a creature or a team names and is not there any more; nothing while all is. */
const props = defineProps({
  /** `[{kind, name}]` of the server. */
  lacks: { type: Array, default: () => [] },
})
const { t } = useI18n()
const names = computed(() => props.lacks.map((one) => one.name).join(", "))
</script>
