<template>
  <button type="button" class="w-8 h-8 rounded-lg flex items-center justify-center text-warm-500 hover:text-iolite hover:bg-iolite/10" aria-haspopup="menu" :title="t('common.more')" :aria-label="`${t('common.more')}: ${name}`"><span class="i-carbon-overflow-menu-horizontal" aria-hidden="true" /></button>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** The "⋯" that opens the menu of the thing called `name`. */
defineProps({ name: { type: String, required: true } })
const { t } = useI18n()
</script>
