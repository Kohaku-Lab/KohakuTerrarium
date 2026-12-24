<template>
  <label v-for="row in rows" :key="row.key" class="flex items-center gap-2" :class="touch ? 'kt-v2-line min-h-14 pl-4 pr-3 py-1.5 border-b kt-text-body text-warm-800 dark:text-warm-100' : 'kt-text-caption text-warm-500'">
    <span class="flex-1 min-w-0">{{ row.label }}</span>
    <select :key="nonce" class="input-field shrink-0 !w-auto" :class="touch ? 'h-11 px-3 kt-text-body' : 'h-7 !py-0 !px-2 kt-text-caption'" :value="row.value" :disabled="busy" :data-test="`spawn-${row.key}`" @change="pick(row.key, $event.target.value)">
      <option v-for="option in row.options" :key="option" :value="option">{{ row.show(option) }}</option>
    </select>
  </label>
</template>

<script setup>
import { computed, ref } from "vue"

import { useI18n } from "@/platform/i18n/i18n"
import { COUNTS, RATIOS, UNLIMITED, asOption, fromOption, optionsFor } from "@/features/graph/model/data/spawn"

/**
 * Selects for spawn limits: `limits` holds the ones to show of `limit`,
 * `first` and `ratio` with their values, `labels` what each is called.
 * `change` gets the picked one and may be refused.
 */
const props = defineProps({
  limits: { type: Object, required: true },
  labels: { type: Object, required: true },
  change: { type: Function, required: true },
  touch: { type: Boolean, default: false },
})

const { t } = useI18n()
const busy = ref(false)
const nonce = ref(0)

const showCount = (option) => (option === UNLIMITED ? t("graph.team.unlimited") : option)
const showRatio = (option) => `${Math.round(Number(option) * 100)}%`

const rows = computed(() =>
  Object.entries(props.limits).map(([key, value]) => ({
    key,
    label: props.labels[key],
    value: asOption(value),
    options: key === "ratio" ? optionsFor(RATIOS, value) : [...optionsFor(COUNTS, value), UNLIMITED],
    show: key === "ratio" ? showRatio : showCount,
  })),
)

async function pick(key, option) {
  busy.value = true
  try {
    await props.change({ [key]: fromOption(option) })
  } finally {
    busy.value = false
    // Shows the server's value again when the change was refused.
    nonce.value += 1
  }
}
</script>
