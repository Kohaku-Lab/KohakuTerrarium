<template>
  <button type="button" :class="LINK" class="-ml-1 flex items-center gap-1.5" :aria-expanded="showing" data-test="setup-show" @click="showing = !showing"><span class="i-carbon-idea" aria-hidden="true" />{{ t("connect.show") }}<span :class="showing ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" aria-hidden="true" /></button>
</template>

<script setup>
import { LINK } from "@/features/accounts/hosts/fields/styles"
import { useI18n } from "@/platform/i18n/i18n"
import { showing } from "@/state/setup/state"

/** Offers to be led through a way, step by step. */
const { t } = useI18n()
</script>
