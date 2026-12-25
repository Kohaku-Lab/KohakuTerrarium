<template>
  <SettingsGroup :title="t('raise.wakes.itself')" data-test="raise-waking">
    <div v-for="(one, at) in triggers" :key="at" class="px-4 py-3 flex flex-col gap-2">
      <div class="flex items-center gap-2 flex-wrap">
        <template v-if="one.type === 'timer'">
          <span class="kt-text-body text-warm-800 dark:text-warm-100">{{ t("raise.wakes.every") }}</span>
          <KInput class="!w-20" type="number" min="1" :aria-label="t('raise.wakes.every')" :model-value="span(one).n" data-test="raise-timer-number" @update:model-value="setSpan(at, $event, span(one).size)" />
          <KSelect :model-value="span(one).size" :options="units" :aria-label="t('raise.wakes.unit')" data-test="raise-timer-unit" @update:model-value="setSpan(at, span(one).n, Number($event))" />
        </template>
        <template v-else-if="one.type === 'schedule'">
          <KSelect :model-value="kindOf(daysOf(one))" :options="dayKinds(one)" :aria-label="t('raise.at.days')" data-test="raise-schedule-days" @update:model-value="setDayKind(at, $event)" />
          <KSelect :model-value="timeOf(one).key" :options="kinds" :aria-label="t('raise.at.when')" data-test="raise-schedule-kind" @update:model-value="setTime(at, $event, FIRST[$event])" />
          <KInput :class="timeOf(one).key === 'daily_at' ? '!w-36' : '!w-20'" :type="timeOf(one).key === 'daily_at' ? 'time' : 'number'" :min="RANGE[timeOf(one).key]?.[0]" :max="RANGE[timeOf(one).key]?.[1]" :aria-label="t('raise.at.when')" :model-value="timeOf(one).value" data-test="raise-schedule-time" @update:model-value="typeTime(at, timeOf(one).key, $event)" />
        </template>
        <span v-else class="kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ one.name || one.type }}</span>
        <span class="flex-1" />
        <button type="button" class="h-8 w-8 rounded-lg flex items-center justify-center text-warm-500 hover:bg-coral/10 hover:text-coral" :title="t('studio.common.delete')" :aria-label="t('studio.common.delete')" @click="remove(at)"><span class="i-carbon-trash-can" /></button>
        <WakingDays v-if="one.type === 'schedule' && daysOf(one).length" :model-value="daysOf(one)" @update:model-value="setDays(at, $event)" />
      </div>
      <textarea :value="one.prompt || ''" rows="2" class="kt-v2-edge w-full rounded-lg border bg-[var(--v2-card)] px-3 py-2 kt-text-body text-warm-800 dark:text-warm-100 outline-none focus:border-iolite resize-y" :placeholder="t('raise.wakes.prompt')" :aria-label="t('raise.wakes.prompt')" data-test="raise-timer-prompt" @input="change(at, { prompt: $event.target.value })" />
    </div>
    <button type="button" class="w-full px-4 py-3 flex items-center gap-2 text-left kt-text-body text-iolite dark:text-iolite-light hover:bg-iolite/5" data-test="raise-timer-add" @click="add({ type: 'timer', options: { interval: 3600 }, prompt: '' })"><span class="i-carbon-add" />{{ t("raise.wakes.addTimer") }}</button>
    <button type="button" class="w-full px-4 py-3 flex items-center gap-2 text-left kt-text-body text-iolite dark:text-iolite-light hover:bg-iolite/5" data-test="raise-schedule-add" @click="add({ type: 'schedule', options: { daily_at: FIRST.daily_at }, prompt: '' })"><span class="i-carbon-time" />{{ t("raise.at.add") }}</button>
  </SettingsGroup>
</template>

<script setup>
import { computed } from "vue"

import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import KInput from "@/features/studio/common/KInput.vue"
import KSelect from "@/features/studio/common/KSelect.vue"
import { KINDS, SCHEDULE, daysOf, kindOf, timeOf } from "@/features/studio/raise/anatomy/schedule"
import WakingDays from "@/features/studio/raise/anatomy/WakingDays.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** The times at which a creature wakes by itself: the timers and schedules of `triggers:`, and what else stands there. */
const props = defineProps({ triggers: { type: Array, default: () => [] } })
const emit = defineEmits(["update"])

const { t } = useI18n()
const SIZES = [
  [86400, "days"],
  [3600, "hours"],
  [60, "minutes"],
  [1, "seconds"],
]
const FIRST = { daily_at: "09:00", hourly_at: 0, every_minutes: 30 }
const RANGE = { hourly_at: [0, 59], every_minutes: [1, 1440] }
const kinds = computed(() => SCHEDULE.map((value) => ({ value, label: t(`raise.at.${value}`) })))
const units = computed(() => SIZES.map(([value, unit]) => ({ value, label: t(`raise.unit.${unit}`) })))

function span(one) {
  const seconds = Number(one.options?.interval ?? one.interval ?? 60) || 60
  const size = SIZES.find(([value]) => seconds >= value && seconds % value === 0)?.[0] ?? 1
  return { n: seconds / size, size }
}

function change(at, changes) {
  emit(
    "update",
    props.triggers.map((one, i) => (i === at ? { ...one, ...changes } : one)),
  )
}

function setSpan(at, n, size) {
  const interval = Number(n) * size
  if (!(interval > 0)) return
  const one = props.triggers[at]
  change(at, "interval" in one ? { interval } : { options: { ...one.options, interval } })
}

/** What the days of a schedule can be; "both" only where its config names both. */
function dayKinds(one) {
  const all = ["", ...Object.keys(KINDS)]
  if (kindOf(daysOf(one)) === "both") all.push("both")
  return all.map((value) => ({ value, label: t(`raise.at.${value || "all"}`) }))
}

/** Give a schedule `values` in its options, in place of what it has under `keys`. */
function setWhen(at, keys, values) {
  const one = props.triggers[at]
  const without = (all) => Object.fromEntries(Object.entries(all || {}).filter(([name]) => !keys.includes(name)))
  const { options, ...rest } = one
  const left = { ...without(options), ...values }
  const next = { ...without(rest), ...(Object.keys(left).length ? { options: left } : {}) }
  emit(
    "update",
    props.triggers.map((other, i) => (i === at ? next : other)),
  )
}

/** Give a schedule its one time; `key` says of which kind. */
const setTime = (at, key, value) => setWhen(at, SCHEDULE, { [key]: value })

/** Give a schedule its days; none for every day. */
const setDays = (at, days) => setWhen(at, ["days"], days.length ? { days } : {})

/** Have it wake on days of `kind`: those it has already, else the first one. */
function setDayKind(at, kind) {
  const { days = [], first } = KINDS[kind] || {}
  const kept = daysOf(props.triggers[at]).filter((day) => days.includes(day))
  setDays(at, kept.length || !kind ? kept : [first])
}

function typeTime(at, key, typed) {
  if (key === "daily_at") return typed && setTime(at, key, typed)
  const [first, last] = RANGE[key]
  const n = Number(typed)
  if (typed !== "" && Number.isInteger(n) && n >= first && n <= last) setTime(at, key, n)
}

function add(trigger) {
  emit("update", [...props.triggers, trigger])
}

function remove(at) {
  emit(
    "update",
    props.triggers.filter((_, i) => i !== at),
  )
}
</script>
