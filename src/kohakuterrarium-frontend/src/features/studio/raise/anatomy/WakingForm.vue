<template>
  <SettingsGroup :title="t('raise.wakes.itself')" data-test="raise-waking">
    <div v-for="(one, at) in triggers" :key="at" class="px-4 py-3 flex flex-col gap-2">
      <div class="flex items-center gap-2 flex-wrap">
        <template v-if="one.type === 'timer'">
          <span class="kt-text-body text-warm-800 dark:text-warm-100">{{ t("raise.wakes.every") }}</span>
          <KInput class="!w-20" type="number" min="1" :aria-label="t('raise.wakes.every')" :model-value="span(one).n" data-test="raise-timer-number" @update:model-value="setSpan(at, $event, span(one).size)" />
          <KSelect :model-value="span(one).size" :options="units" :aria-label="t('raise.wakes.unit')" data-test="raise-timer-unit" @update:model-value="setSpan(at, span(one).n, Number($event))" />
        </template>
        <WakingTime v-else-if="one.type === 'schedule'" :trigger="one" @update="replace(at, $event)" />
        <span v-else class="kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ one.name || one.type }}</span>
        <span class="flex-1" />
        <button type="button" class="h-8 w-8 rounded-lg flex items-center justify-center text-warm-500 hover:bg-coral/10 hover:text-coral" :title="t('studio.common.delete')" :aria-label="t('studio.common.delete')" @click="remove(at)"><span class="i-carbon-trash-can" /></button>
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
import { FIRST } from "@/features/studio/raise/anatomy/schedule"
import WakingTime from "@/features/studio/raise/anatomy/WakingTime.vue"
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
const units = computed(() => SIZES.map(([value, unit]) => ({ value, label: t(`raise.unit.${unit}`) })))

function span(one) {
  const seconds = Number(one.options?.interval ?? one.interval ?? 60) || 60
  const size = SIZES.find(([value]) => seconds >= value && seconds % value === 0)?.[0] ?? 1
  return { n: seconds / size, size }
}

function replace(at, trigger) {
  emit(
    "update",
    props.triggers.map((one, i) => (i === at ? trigger : one)),
  )
}

const change = (at, changes) => replace(at, { ...props.triggers[at], ...changes })

function setSpan(at, n, size) {
  const interval = Number(n) * size
  if (!(interval > 0)) return
  const one = props.triggers[at]
  change(at, "interval" in one ? { interval } : { options: { ...one.options, interval } })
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
