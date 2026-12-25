<template>
  <div class="my-2 min-h-8 flex items-center gap-2 text-[13.5px] text-amber-shadow dark:text-amber-light" data-test="waits-below"><span class="i-carbon-warning-alt shrink-0" />{{ count > 1 ? t("touch.session.waitBelow", { n: count }) : t("touch.session.waitsBelow") }}</div>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** Where approvals were asked in the transcript, `count` of them, while the dock under it shows them to be answered. */
defineProps({ count: { type: Number, default: 1 } })

const { t } = useI18n()
</script>
