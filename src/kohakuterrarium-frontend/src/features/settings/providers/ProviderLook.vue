<template>
  <div v-if="look" class="flex items-start gap-2 px-4 pb-3 kt-text-caption" role="status" data-provider-look>
    <span class="mt-0.5 shrink-0" :class="look.busy ? 'i-carbon-circle-dash animate-spin text-warm-400' : look.ok ? 'i-carbon-checkmark text-aquamarine' : 'i-carbon-warning-alt text-coral'" aria-hidden="true" />
    <p v-if="look.busy" class="m-0 text-warm-500">{{ t("settings.providers.looking") }}</p>
    <div v-else class="min-w-0 [overflow-wrap:anywhere]">
      <p class="m-0 text-warm-700 dark:text-warm-200">{{ look.title }}</p>
      <p v-if="look.cause" class="m-0 mt-0.5 text-warm-500">{{ look.cause }}</p>
      <p v-if="look.detail" class="m-0 mt-0.5 text-warm-500 font-mono">{{ look.detail }}</p>
    </div>
  </div>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** One line under a provider: whether its address and its key work. */
defineProps({ look: { type: Object, default: null } })
const { t } = useI18n()
</script>
