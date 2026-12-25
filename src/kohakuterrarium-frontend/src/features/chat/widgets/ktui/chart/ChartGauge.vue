<template>
  <!-- One value against its range. -->
  <figure class="ktui-chart" data-test="ktui-chart" data-kind="gauge">
    <figcaption v-if="title" class="ktui-section-title">{{ title }}</figcaption>
    <svg :viewBox="`0 0 ${W} ${H}`" :style="{ maxWidth: `${(Math.min(height, H) / H) * W}px` }" class="ktui-gauge" role="img" :aria-label="`${name || title || t('chat.chart.name')}: ${full(value)}`">
      <path :d="arc(1)" class="ktui-gauge-track" />
      <path v-if="share > 0" :d="arc(share)" class="ktui-gauge-fill" />
      <text :x="W / 2" :y="BASE - 6" text-anchor="middle" class="ktui-gauge-value">{{ full(value) }}</text>
      <text :x="W / 2" :y="H - 6" text-anchor="middle" class="ktui-chart-axis-label">{{ fitText(name, 2 * R - 60, 12) }}</text>
      <text :x="W / 2 - R" :y="H - 6" text-anchor="middle" class="ktui-chart-tick">{{ full(low) }}</text>
      <text :x="W / 2 + R" :y="H - 6" text-anchor="middle" class="ktui-chart-tick">{{ full(high) }}</text>
    </svg>
  </figure>
</template>

<script setup>
import { computed } from "vue"

import { useKtUiText } from "@/features/chat/widgets/ktui/elements/text.js"
import { finite, fitText, valueFormat } from "./scale.js"
import { readSeries } from "./series.js"
import { useChartLocale } from "./useChartLocale.js"

const props = defineProps({
  series: { type: Array, default: () => [] },
  title: { type: String, default: "" },
  height: { type: Number, default: 240 },
  min: { type: Number, default: null },
  max: { type: Number, default: null },
})

const W = 280
const H = 140
const R = 100
const BASE = H - 26

const t = useKtUiText()
const locale = useChartLocale()

const read = computed(() => readSeries(props.series.slice(0, 1), props.title, () => ""))
const full = computed(() => valueFormat(read.value.unit, locale.value))
const low = computed(() => (finite(props.min) ? props.min : 0))
const high = computed(() => (finite(props.max) ? props.max : 100))
const value = computed(() => read.value.series[0]?.data[0] ?? null)
const name = computed(() => read.value.series[0]?.name ?? "")
const share = computed(() => {
  if (!finite(value.value)) return 0
  return Math.min(1, Math.max(0, (value.value - low.value) / (high.value - low.value || 1)))
})

function arc(part) {
  const angle = Math.PI * (1 - part)
  return `M${W / 2 - R},${BASE} A${R},${R} 0 0,1 ${(W / 2 + Math.cos(angle) * R).toFixed(2)},${(BASE - Math.sin(angle) * R).toFixed(2)}`
}
</script>
