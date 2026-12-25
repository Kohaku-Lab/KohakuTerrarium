<template>
  <div class="flex flex-col items-start gap-1" data-test="raise-wakes">
    <p class="m-0 kt-text-caption text-warm-500">{{ t("raise.wakes.rests") }}</p>
    <button v-for="one in wakes" :key="one.id" type="button" class="kt-tap-around text-left kt-text-caption text-iolite dark:text-iolite-light hover:underline disabled:opacity-40" :title="whenNext(one.at, t, locale.locale)" :disabled="busy" :data-test="`raise-wake-${one.id}`" @click="$emit('wake', one.id)"><span class="i-carbon-alarm align-[-2px] mr-1" aria-hidden="true" />{{ t("raise.wakes.now", { time: clockTime(one.at) }) }}</button>
  </div>
</template>

<script setup>
import { whenNext } from "@/features/gems/model/times"
import { useI18n } from "@/platform/i18n/i18n"
import { useLocaleStore } from "@/platform/i18n/locale"
import "@/platform/i18n/gemsTexts"
import { clockTime } from "@/platform/time/clockTime"

/** That the clock does not wake a creature on trial, and one press for each of its times that sends what the clock would. */
defineProps({
  /** `{id, at}` each, `at` in seconds since 1970. */
  wakes: { type: Array, required: true },
  busy: { type: Boolean, default: false },
})
defineEmits(["wake"])

const { t } = useI18n()
const locale = useLocaleStore()
</script>
