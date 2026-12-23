<template>
  <span v-if="state === 'processing'" class="i-carbon-circle-dash animate-spin text-aquamarine shrink-0" role="img" :aria-label="t('common.status.processing')" />
  <span v-else-if="state === 'waiting'" class="i-carbon-warning-alt text-amber shrink-0" role="img" :aria-label="t('touch.ask.waits')" />
  <StatusDot v-else :status="state" />
</template>

<script setup>
import StatusDot from "@/components/common/StatusDot.vue"
import { useI18n } from "@/utils/i18n"

/** What a creature does now: a turning ring at work ("processing"), an amber warning sign while it waits for the user ("waiting"), an amber dot when "idle", a grey one when "stopped". */
defineProps({ state: { type: String, required: true } })

const { t } = useI18n()
</script>
