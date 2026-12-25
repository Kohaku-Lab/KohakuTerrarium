<template>
  <!-- A grid of cells, darker where the value is larger; below zero in the warm hue. -->
  <figure class="ktui-chart" data-test="ktui-chart" data-kind="heatmap">
    <figcaption v-if="title" class="ktui-section-title">{{ title }}</figcaption>
    <div v-if="!values.length" class="ktui-chart-empty" data-test="ktui-chart-empty">{{ t("chat.chart.empty") }}</div>
    <template v-else>
      <div class="ktui-heatmap" :style="{ gridTemplateColumns: `max-content repeat(${columnCount}, minmax(2rem, 1fr))` }" role="table" :aria-label="title || t('chat.chart.name')">
        <span />
        <span v-for="(label, i) in columnLabels" :key="`h${i}`" class="ktui-heatmap-head" role="columnheader" :title="label">{{ label }}</span>
        <template v-for="(row, r) in rows" :key="`r${r}`">
          <span class="ktui-heatmap-head ktui-heatmap-row" role="rowheader" :title="row.name">{{ row.name }}</span>
          <span v-for="(cell, c) in row.cells" :key="c" class="ktui-heatmap-cell" role="cell" :class="{ 'ktui-heatmap-strong': cell.strong }" :style="{ background: cell.color }" :title="cell.title">{{ cell.text }}</span>
        </template>
      </div>
      <div class="ktui-heatmap-scale" aria-hidden="true">
        <span>{{ axisText(low) }}</span
        ><i :style="{ background: ramp }" /><span>{{ axisText(high) }}</span>
      </div>
    </template>
  </figure>
</template>

<script setup>
import { computed } from "vue"

import { toDisplay } from "@/features/chat/widgets/ktui/live/expr.js"
import { useKtUiText } from "@/features/chat/widgets/ktui/elements/text.js"
import { axisFormat, finite, valueFormat, valueScale } from "./scale.js"
import { numbers, readSeries } from "./series.js"
import { useChartLocale } from "./useChartLocale.js"

const props = defineProps({
  labels: { type: Array, default: () => [] },
  series: { type: Array, default: () => [] },
  title: { type: String, default: "" },
  min: { type: Number, default: null },
  max: { type: Number, default: null },
})

// The share of the full colour from which a cell needs white text.
const STRONG = 0.74

const t = useKtUiText()
const locale = useChartLocale()

const read = computed(() => readSeries(props.series, props.title, (n) => t("chat.chart.series", { n })))
const data = computed(() => read.value.series.map((s) => ({ name: s.name, cells: numbers(s.data) })))
const columnCount = computed(() => Math.max(props.labels.length, ...data.value.map((r) => r.cells.length), 1))
const columnLabels = computed(() => Array.from({ length: columnCount.value }, (_, i) => String(toDisplay(props.labels[i] ?? ""))))
const values = computed(() => data.value.flatMap((r) => r.cells.filter(finite)))
const scale = computed(() => valueScale(values.value))
const low = computed(() => (finite(props.min) ? props.min : scale.value.low))
const high = computed(() => (finite(props.max) ? props.max : scale.value.high))
const full = computed(() => valueFormat(read.value.unit, locale.value))
const axisText = computed(() => axisFormat({ low: low.value, high: high.value, step: scale.value.step }, read.value.unit, locale.value))

// Zero is the quiet middle of a scale with both signs; otherwise the colour grows from its low end.
const signed = computed(() => low.value < 0 && high.value > 0)
const reach = computed(() => Math.max(Math.abs(low.value), Math.abs(high.value)))
const share = (v) => {
  const raw = signed.value ? v / reach.value : (v - low.value) / (high.value - low.value || 1)
  return Math.min(1, Math.max(-1, raw))
}
const tint = (part) => `color-mix(in srgb, var(--kg-solid-${part < 0 ? "amber" : "iolite"}) ${Math.round(8 + Math.abs(part) * 92)}%, var(--kg-card))`

const rows = computed(() =>
  data.value.map((row) => ({
    name: row.name,
    cells: Array.from({ length: columnCount.value }, (_, i) => {
      const v = row.cells[i]
      if (!finite(v)) return { text: "", title: "", color: "transparent", strong: false }
      const part = share(v)
      return { text: full.value(v), title: [row.name, columnLabels.value[i], full.value(v)].filter(Boolean).join(" · "), color: tint(part), strong: Math.abs(part) > STRONG }
    }),
  })),
)
const ramp = computed(() => (signed.value ? `linear-gradient(90deg, ${tint(share(low.value))}, var(--kg-card) ${Math.round((-low.value / (high.value - low.value)) * 100)}%, ${tint(share(high.value))})` : `linear-gradient(90deg, ${tint(0)}, ${tint(1)})`))
</script>
