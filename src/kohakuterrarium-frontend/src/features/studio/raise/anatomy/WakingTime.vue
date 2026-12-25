<template>
  <KSelect :model-value="kindOf(days)" :options="dayKinds" :aria-label="t('raise.at.days')" data-test="raise-schedule-days" @update:model-value="setDayKind" />
  <KSelect :model-value="time.key" :options="kinds" :aria-label="t('raise.at.when')" data-test="raise-schedule-kind" @update:model-value="setTime($event, FIRST[$event])" />
  <KInput :class="time.key === 'daily_at' ? '!w-36' : '!w-20'" :type="time.key === 'daily_at' ? 'time' : 'number'" :min="RANGE[time.key]?.[0]" :max="RANGE[time.key]?.[1]" :aria-label="t('raise.at.when')" :model-value="time.value" required data-test="raise-schedule-time" @update:model-value="typeTime" />
  <WakingDays v-if="days.length" class="order-last" :model-value="days" @update:model-value="setDays" />
</template>

<script setup>
import { computed } from "vue"

import KInput from "@/features/studio/common/KInput.vue"
import KSelect from "@/features/studio/common/KSelect.vue"
import { FIRST, KINDS, RANGE, SCHEDULE, daysOf, kindOf, timeOf } from "@/features/studio/raise/anatomy/schedule"
import WakingDays from "@/features/studio/raise/anatomy/WakingDays.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** The days and the time of one `type: schedule` trigger, as the fields of a row that wraps. */
const props = defineProps({ trigger: { type: Object, required: true } })
const emit = defineEmits(["update"])

const { t } = useI18n()
const days = computed(() => daysOf(props.trigger))
const time = computed(() => timeOf(props.trigger))
const kinds = computed(() => SCHEDULE.map((value) => ({ value, label: t(`raise.at.${value}`) })))

/** What the days can be; "both" only where its config names both. */
const dayKinds = computed(() => {
  const all = ["", ...Object.keys(KINDS)]
  if (kindOf(days.value) === "both") all.push("both")
  return all.map((value) => ({ value, label: t(`raise.at.${value || "all"}`) }))
})

/** Give it `values` in its options, in place of what it has under `keys`. */
function setWhen(keys, values) {
  const without = (all) => Object.fromEntries(Object.entries(all || {}).filter(([name]) => !keys.includes(name)))
  const { options, ...rest } = props.trigger
  const left = { ...without(options), ...values }
  emit("update", { ...without(rest), ...(Object.keys(left).length ? { options: left } : {}) })
}

/** Give it its one time; `key` says of which kind. */
const setTime = (key, value) => setWhen(SCHEDULE, { [key]: value })

/** Give it its days; none for every day. */
const setDays = (named) => setWhen(["days"], named.length ? { days: named } : {})

/** Have it wake on days of `kind`: those it has already, else the first one. */
function setDayKind(kind) {
  const { days: known = [], first } = KINDS[kind] || {}
  const kept = days.value.filter((day) => known.includes(day))
  setDays(kept.length || !kind ? kept : [first])
}

function typeTime(typed) {
  const { key } = time.value
  if (key === "daily_at") return typed && setTime(key, typed)
  const [first, last] = RANGE[key]
  const n = Number(typed)
  if (typed !== "" && Number.isInteger(n) && n >= first && n <= last) setTime(key, n)
}
</script>
