<template>
  <div class="basis-full flex flex-col gap-2">
    <div v-for="kind in shown" :key="kind" class="flex flex-wrap gap-1.5 [@media(pointer:coarse)]:gap-3" role="group" :aria-label="t(`raise.at.${kind}`)">
      <button v-for="day in KINDS[kind].days" :key="day" type="button" class="kt-choice min-w-9 justify-center" :aria-pressed="modelValue.includes(day)" :disabled="modelValue.length === 1 && modelValue[0] === day" :title="modelValue.length === 1 && modelValue[0] === day ? t('raise.at.oneDay') : undefined" :data-test="`raise-day-${day}`" @click="toggle(day)">{{ label(day) }}</button>
    </div>
    <p v-if="modelValue.some((day) => day > 28)" class="m-0 kt-text-caption text-warm-500" data-test="raise-days-short">{{ t("raise.at.short") }}</p>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { KINDS, kindOf } from "@/features/triggers/schedule"
import { LAST, WEEKDAYS, readDays, weekdayName } from "@/platform/time/dayNames"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/studioTexts"

/** The weekdays or the days of the month on which a creature wakes; one of them always stays. */
const props = defineProps({ modelValue: { type: Array, required: true } })
const emit = defineEmits(["update:modelValue"])

const { t } = useI18n()
const shown = computed(() => ({ both: ["week", "month"] })[kindOf(props.modelValue)] || [kindOf(props.modelValue)])

function label(day) {
  if (day === LAST) return t("raise.at.last")
  return WEEKDAYS.includes(day) ? weekdayName(day, "short") : day
}

function toggle(day) {
  const { modelValue: days } = props
  emit("update:modelValue", readDays(days.includes(day) ? days.filter((one) => one !== day) : [...days, day]))
}
</script>
