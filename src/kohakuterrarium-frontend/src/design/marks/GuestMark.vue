<template>
  <span class="i-carbon-partnership text-taaffeite dark:text-taaffeite-light shrink-0" :title="t('guests.markHint')" role="img" :aria-label="t('guests.markHint')" data-test="guest-mark" />
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** Marks a creature that is a Symbiont: an agent that runs outside KT. */
const { t } = useI18n()
</script>
