<template>
  <span v-if="state === 'processing'" class="i-carbon-circle-dash animate-spin text-[var(--kg-ink-aquamarine)] shrink-0" role="img" :aria-label="t('common.status.processing')" />
  <span v-else-if="state === 'waiting'" class="shrink-0" :class="ASKS_SIGN" role="img" :aria-label="t('touch.ask.waits')" />
  <span v-else-if="state === 'asked'" class="shrink-0" :class="OPEN_SIGN" role="img" :aria-label="t('question.list')" />
  <span v-else-if="state === 'outage'" class="i-carbon-time text-amber shrink-0" role="img" :title="t('outage.state')" :aria-label="t('outage.state')" />
  <span v-else-if="state === 'away'" class="i-carbon-cloud-offline text-warm-400 shrink-0" role="img" :title="t('machine.awayShort')" :aria-label="t('machine.awayShort')" />
  <StatusDot v-else :status="state" />
</template>

<script setup>
import { ASKS_SIGN, OPEN_SIGN } from "@/design/signs"
import StatusDot from "@/design/marks/StatusDot.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** What a creature does now: a turning ring at work ("processing"), an amber question mark while it waits for the user ("waiting"), a grey one while it rests with a question left open ("asked"), an amber clock while the service of its model does not answer ("outage"), a hollow ring when "idle", a grey one when "stopped", a grey cloud while its machine is "away". */
defineProps({ state: { type: String, required: true } })

const { t } = useI18n()
</script>
