<template>
  <KSelect v-if="!happens" :model-value="kindOf(days)" :options="dayKinds" :aria-label="t('raise.at.days')" data-test="raise-schedule-days" @update:model-value="setDayKind" />
  <KSelect :model-value="rule?.what || time.key" :options="kinds" :aria-label="t('raise.at.when')" data-test="raise-schedule-kind" @update:model-value="setKind" />
  <template v-if="rule">
    <WakingHappening :rule="rule" @update="setWhen(RULE, $event)" />
    <KSelect :model-value="kindOf(days)" :options="dayKinds" :aria-label="t('raise.at.days')" data-test="raise-schedule-days" @update:model-value="setDayKind" />
  </template>
  <KInput v-else :class="time.key === 'daily_at' ? '!w-36' : '!w-20'" :type="time.key === 'daily_at' ? 'time' : 'number'" :min="RANGE[time.key]?.[0]" :max="RANGE[time.key]?.[1]" :aria-label="t('raise.at.when')" :model-value="time.value" required data-test="raise-schedule-time" @update:model-value="typeTime" />
  <WakingDays v-if="days.length" class="order-last" :model-value="days" @update:model-value="setDays" />
</template>

<script setup>
import { computed } from "vue"

import KInput from "@/design/form/KInput.vue"
import KSelect from "@/design/form/KSelect.vue"
import { HAPPENINGS, RULE, happeningOf } from "@/features/triggers/happenings"
import { FIRST, KINDS, RANGE, SCHEDULE, daysOf, kindOf, timeOf } from "@/features/triggers/schedule"
import WakingDays from "@/features/triggers/WakingDays.vue"
import WakingHappening from "@/features/triggers/WakingHappening.vue"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/studioTexts"

/** The days and the time of one `type: schedule` trigger, or what happens for one of `type:
    happening`, as the fields of a row that wraps. */
const props = defineProps({
  trigger: { type: Object, required: true },
  /** Whether it can only be something that happens. */
  happens: { type: Boolean, default: false },
})
const emit = defineEmits(["update"])

const { t } = useI18n()
const days = computed(() => daysOf(props.trigger))
const time = computed(() => timeOf(props.trigger))
/** What happens; null for a time. */
const rule = computed(() => happeningOf(props.trigger))

const kinds = computed(() => {
  const { what } = rule.value || {}
  const other = what && !HAPPENINGS.includes(what) ? [{ value: what, label: t("raise.on.other", { what }) }] : []
  const times = props.happens ? [] : SCHEDULE.map((value) => ({ value, label: t(`raise.at.${value}`) }))
  return [...times, ...HAPPENINGS.map((value) => ({ value, label: t(`raise.on.${value}`) })), ...other]
})

/** What the days can be; "both" only where its config names both. */
const dayKinds = computed(() => {
  const all = ["", ...Object.keys(KINDS)]
  if (kindOf(days.value) === "both") all.push("both")
  return all.map((value) => ({ value, label: t(`raise.at.${value || "all"}`) }))
})

/** Give it `values` in its options, in place of what it has under `keys`; `more` is beside them. */
function setWhen(keys, values, more = {}) {
  const without = (all) => Object.fromEntries(Object.entries(all || {}).filter(([name]) => !keys.includes(name)))
  const { options, ...rest } = props.trigger
  const left = { ...without(options), ...values }
  emit("update", { ...without(rest), ...more, ...(Object.keys(left).length ? { options: left } : {}) })
}

/** Have it wake at a time or by something that happens; its days stay. */
function setKind(kind) {
  const isTime = SCHEDULE.includes(kind)
  const when = isTime ? { [kind]: FIRST[kind] } : { what: kind }
  // The time of day it counts at is the same for everything that happens.
  if (!isTime && rule.value?.between) when.between = rule.value.between
  setWhen([...SCHEDULE, ...RULE], when, props.trigger.type ? { type: isTime ? "schedule" : "happening" } : {})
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
