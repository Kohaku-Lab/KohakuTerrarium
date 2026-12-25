<template>
  <form class="flex flex-col gap-3 p-1" data-test="design-wake-editor" @submit.prevent="$emit('done')">
    <div class="flex items-center gap-2 flex-wrap">
      <template v-if="trigger.type === 'timer'">
        <span class="kt-text-body text-warm-800 dark:text-warm-100">{{ t("raise.wakes.every") }}</span>
        <KInput class="!w-20" type="number" min="1" :aria-label="t('raise.wakes.every')" :model-value="span.n" data-test="raise-timer-number" @update:model-value="setSpan($event, span.size)" />
        <KSelect :model-value="span.size" :options="units" :aria-label="t('raise.wakes.unit')" data-test="raise-timer-unit" @update:model-value="setSpan(span.n, Number($event))" />
      </template>
      <WakingTime v-else :trigger="trigger" @update="$emit('update', $event)" />
    </div>
    <textarea :value="trigger.prompt || ''" rows="3" class="kt-v2-edge w-full rounded-lg border bg-[var(--v2-card)] px-3 py-2 kt-text-body text-warm-800 dark:text-warm-100 outline-none focus:border-iolite resize-y" :placeholder="t('raise.wakes.prompt')" :aria-label="t('raise.wakes.prompt')" data-test="raise-timer-prompt" @input="$emit('update', { ...trigger, prompt: $event.target.value })" />
    <div class="flex items-center justify-between">
      <KButton variant="ghost" size="sm" icon="i-carbon-trash-can" data-test="design-wake-remove" @click="$emit('remove')">{{ t("studio.common.delete") }}</KButton>
      <KButton variant="secondary" size="sm" type="submit">{{ t("design.done") }}</KButton>
    </div>
  </form>
</template>

<script setup>
import { computed } from "vue"

import KButton from "@/features/studio/common/KButton.vue"
import KInput from "@/features/studio/common/KInput.vue"
import KSelect from "@/features/studio/common/KSelect.vue"
import WakingTime from "@/features/studio/raise/anatomy/WakingTime.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** One timer or schedule of `triggers:`: when it is, and what the creature is told then. */
const props = defineProps({ trigger: { type: Object, required: true } })
const emit = defineEmits(["update", "remove", "done"])

const SIZES = [
  [86400, "days"],
  [3600, "hours"],
  [60, "minutes"],
  [1, "seconds"],
]
const { t } = useI18n()
const units = computed(() => SIZES.map(([value, unit]) => ({ value, label: t(`raise.unit.${unit}`) })))
const span = computed(() => {
  const seconds = Number(props.trigger.options?.interval ?? props.trigger.interval ?? 60) || 60
  const size = SIZES.find(([value]) => seconds >= value && seconds % value === 0)?.[0] ?? 1
  return { n: seconds / size, size }
})

function setSpan(n, size) {
  const interval = Number(n) * size
  if (!(interval > 0)) return
  const one = props.trigger
  emit("update", "interval" in one ? { ...one, interval } : { ...one, options: { ...one.options, interval } })
}
</script>
