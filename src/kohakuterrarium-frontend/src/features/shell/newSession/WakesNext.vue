<template>
  <p class="m-0 flex items-baseline gap-1.5 kt-text-caption text-warm-500" data-test="wakes-next"><span class="i-carbon-alarm shrink-0 self-center" aria-hidden="true" />{{ t("lab.new.wakes", { when: whenNext(at, t, locale.locale) }) }}</p>
</template>

<script setup>
import { whenNext } from "@/features/gems/model/times"
import { useI18n } from "@/platform/i18n/i18n"
import { useLocaleStore } from "@/platform/i18n/locale"
import "@/platform/i18n/gemsTexts"

/** One quiet line: when a creature wakes by itself next, and that KT has to be open for it. */
defineProps({
  /** In seconds since 1970. */
  at: { type: Number, required: true },
})

const { t } = useI18n()
const locale = useLocaleStore()
</script>
