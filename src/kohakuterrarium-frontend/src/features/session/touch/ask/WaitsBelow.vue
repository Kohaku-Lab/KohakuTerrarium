<template>
  <div class="my-2 min-h-8 flex items-center gap-2 text-[13.5px] text-amber-shadow dark:text-amber-light" data-test="waits-below"><span class="i-carbon-warning-alt shrink-0" />{{ t("touch.session.waitsBelow") }}</div>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** Where an approval was asked in the transcript, while the dock under it shows it to be answered. */
const { t } = useI18n()
</script>
