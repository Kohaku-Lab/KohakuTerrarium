<template>
  <span v-if="mark === 'asks'" class="ml-1.5 inline-block align-middle kt-text-caption" :class="ASKS_SIGN" role="img" :aria-label="t('raise.talk.asks')" :title="t('raise.talk.asks')" data-test="raise-asks" />
  <span v-else-if="mark === 'busy'" class="ml-1.5 inline-block align-middle i-carbon-circle-dash animate-spin kt-text-caption" aria-hidden="true" data-test="raise-busy" />
</template>

<script setup>
import { ASKS_SIGN } from "@/design/signs"
import { useI18n } from "@/platform/i18n/i18n"

/** Beside the name of a conversation: it works, or waits for the user. */
defineProps({ mark: { type: String, default: "" } })

const { t } = useI18n()
</script>
