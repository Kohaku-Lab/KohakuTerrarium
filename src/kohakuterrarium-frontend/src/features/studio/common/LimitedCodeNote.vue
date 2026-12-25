<template>
  <p v-if="access.limited" class="m-0 px-3 py-2 rounded-lg bg-amber/10 kt-text-body text-warm-700 dark:text-warm-200 flex items-start gap-2" data-test="limited-code"><span class="i-carbon-information mt-0.5 shrink-0 text-amber" aria-hidden="true" />{{ withContact(t("studioApp.limited.code")) }}</p>
</template>

<script setup>
import { useAccessStore } from "@/platform/hosts/access"
import { withContact } from "@/platform/hosts/contact"
import { useI18n } from "@/platform/i18n/i18n"

/** Says to a limited account that the code it writes does not run. */
const access = useAccessStore()
const { t } = useI18n()
</script>
