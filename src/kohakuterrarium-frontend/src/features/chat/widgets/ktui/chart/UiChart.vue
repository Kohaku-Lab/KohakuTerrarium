<template>
  <!-- A kt.ui chart: every kind in the four series colours, at its real width. -->
  <component :is="chart" v-bind="given" />
</template>

<script setup>
import { computed } from "vue"

import ChartGauge from "./ChartGauge.vue"
import ChartHeat from "./ChartHeat.vue"
import ChartPie from "./ChartPie.vue"
import ChartPlot from "./ChartPlot.vue"
import ChartRadar from "./ChartRadar.vue"
import "./chart.css"

const props = defineProps({
  kind: { type: String, default: "bar" },
  labels: { type: Array, default: () => [] },
  series: { type: Array, default: () => [] },
  title: { type: String, default: "" },
  height: { type: Number, default: null },
  min: { type: Number, default: null },
  max: { type: Number, default: null },
})

const KINDS = { pie: ChartPie, radar: ChartRadar, heatmap: ChartHeat, gauge: ChartGauge }

const chart = computed(() => KINDS[props.kind] ?? ChartPlot)
const given = computed(() => {
  const wanted = chart.value.props ?? {}
  return Object.fromEntries(Object.entries(props).filter(([name, value]) => name in wanted && value !== null))
})
</script>
