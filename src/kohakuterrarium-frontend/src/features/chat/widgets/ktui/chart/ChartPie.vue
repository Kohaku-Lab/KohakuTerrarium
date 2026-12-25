<template>
  <!-- Shares of a whole: a pie with its parts named, valued and in percent beside it. -->
  <ChartFrame kind="pie" :title="title" :note="note" :empty="!total" :values="table">
    <div ref="root" class="ktui-pie" @pointerleave="at = null">
      <svg :width="size" :height="size" aria-hidden="true" class="ktui-chart-svg">
        <path v-for="(slice, i) in slices" :key="i" :d="slice.d" :fill="slice.color" class="ktui-chart-mark ktui-pie-slice" :class="{ 'ktui-pie-dim': at !== null && at !== i }" @pointerenter="at = i" @pointerdown="at = i" />
      </svg>
      <ul class="ktui-pie-parts">
        <li v-for="(slice, i) in slices" :key="i" :class="{ 'ktui-pie-dim': at !== null && at !== i }" data-test="ktui-pie-part" @pointerenter="at = i">
          <i class="ktui-chart-key ktui-chart-key-dot" :style="{ background: slice.color }" />
          <span class="ktui-pie-name">{{ slice.name }}</span>
          <span class="ktui-pie-value">{{ full(slice.value) }}</span>
          <b class="ktui-pie-share">{{ percent(slice.value / total) }}</b>
        </li>
      </ul>
    </div>
  </ChartFrame>
</template>

<script setup>
import { computed, ref } from "vue"

import { toDisplay } from "@/features/chat/widgets/ktui/live/expr.js"
import { useKtUiText } from "@/features/chat/widgets/ktui/elements/text.js"
import ChartFrame from "./ChartFrame.vue"
import { slicePath } from "./geometry.js"
import { finite, splitUnit, valueFormat } from "./scale.js"
import { MAX_COLORS, OTHERS_COLOR, readSeries, seriesColor } from "./series.js"
import { useChartLocale } from "./useChartLocale.js"

const props = defineProps({
  labels: { type: Array, default: () => [] },
  series: { type: Array, default: () => [] },
  title: { type: String, default: "" },
  height: { type: Number, default: 200 },
})

const t = useKtUiText()
const locale = useChartLocale()
const at = ref(null)

const size = computed(() => Math.max(96, Math.min(props.height, 320)))
const read = computed(() => readSeries(props.series.slice(0, 1), props.title, () => ""))
const full = computed(() => valueFormat(read.value.unit, locale.value))
const percentFormat = computed(() => new Intl.NumberFormat(locale.value, { style: "percent", maximumFractionDigits: 1 }))
const percent = (share) => percentFormat.value.format(share)
const note = computed(() => {
  const { name } = splitUnit(String(toDisplay(props.series[0]?.name ?? "")))
  return name === props.title ? "" : name
})

const parts = computed(() => (read.value.series[0]?.data ?? []).map((v, i) => ({ i, value: finite(v) && v > 0 ? v : 0, raw: v, name: String(toDisplay(props.labels[i] ?? i + 1)) })))
const total = computed(() => parts.value.reduce((sum, part) => sum + part.value, 0))

/** At most four coloured parts: with more, the largest four in their order, and the rest as one. */
const folded = computed(() => {
  const some = parts.value.filter((part) => part.value > 0)
  if (some.length <= MAX_COLORS) return some.map((part, i) => ({ ...part, color: seriesColor(i) }))
  const large = new Set([...some].sort((a, b) => b.value - a.value).slice(0, MAX_COLORS))
  const kept = some.filter((part) => large.has(part)).map((part, i) => ({ ...part, color: seriesColor(i) }))
  const rest = some.filter((part) => !large.has(part))
  if (rest.length === 1) return [...kept, { ...rest[0], color: OTHERS_COLOR }]
  const sum = rest.reduce((n, part) => n + part.value, 0)
  return [...kept, { value: sum, name: t("chat.chart.others", { n: rest.length }), color: OTHERS_COLOR }]
})
const slices = computed(() => {
  const r = size.value / 2 - 2
  let from = 0
  return folded.value.map((part) => {
    const to = from + part.value / total.value
    const d = slicePath(size.value / 2, size.value / 2, r, from, to)
    from = to
    return { ...part, d }
  })
})

const table = () => ({
  head: ["", note.value || t("chat.chart.value"), "%"],
  rows: parts.value.map((part) => [part.name, full.value(part.raw), percent(part.value / total.value)]),
})
</script>
