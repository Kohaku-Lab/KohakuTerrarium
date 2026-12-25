<template>
  <!-- Several measures of a few things around one centre. -->
  <ChartFrame kind="radar" :title="title" :note="note" :legend="legend" :empty="!values.length" :values="table">
    <div class="ktui-chart-box ktui-radar-box" :style="{ maxWidth: `${height}px` }" @pointerleave="at = null">
      <svg class="ktui-radar" :viewBox="`0 0 ${SIZE} ${SIZE}`" preserveAspectRatio="xMidYMid meet" role="img" :aria-label="title || t('chat.chart.name')" data-test="ktui-radar">
        <polygon v-for="ring in RINGS" :key="ring" :points="outline(() => ring)" class="ktui-chart-grid" />
        <line v-for="(axis, i) in axes" :key="`a${i}`" :x1="MID" :y1="MID" :x2="axis.x" :y2="axis.y" class="ktui-chart-grid" />
        <text :x="MID + 4" :y="MID - RADIUS + 11" class="ktui-chart-tick">{{ full(high) }}</text>
        <g v-for="s in ordered" :key="s.key">
          <polygon :points="s.points" :fill="s.quiet ? 'none' : s.color" :stroke="s.color" class="ktui-chart-mark ktui-radar-shape" />
          <template v-if="!s.quiet"><circle v-for="(p, i) in s.corners" :key="i" :cx="p[0]" :cy="p[1]" r="3" :fill="s.color" /></template>
        </g>
        <g v-for="(axis, i) in axes" :key="`t${i}`" class="ktui-radar-axis" @pointerenter="at = i" @pointerdown="at = i">
          <path :d="axis.wedge" class="ktui-radar-hit" />
          <text :x="axis.lx" :y="axis.ly" class="ktui-chart-axis-label" :class="{ 'ktui-chart-on': at === i }" :text-anchor="axis.anchor" dominant-baseline="middle">{{ axis.short }}</text>
        </g>
      </svg>
      <ChartTip v-if="tip" :tip="tip" :width="height" />
    </div>
  </ChartFrame>
</template>

<script setup>
import { computed, ref } from "vue"

import { toDisplay } from "@/features/chat/widgets/ktui/live/expr.js"
import { useKtUiText } from "@/features/chat/widgets/ktui/elements/text.js"
import ChartFrame from "./ChartFrame.vue"
import ChartTip from "./ChartTip.vue"
import { finite, fitText, valueFormat, valueScale } from "./scale.js"
import { OTHERS_COLOR, numbers, readSeries } from "./series.js"
import { useChartLocale } from "./useChartLocale.js"

const props = defineProps({
  labels: { type: Array, default: () => [] },
  series: { type: Array, default: () => [] },
  title: { type: String, default: "" },
  height: { type: Number, default: 240 },
  min: { type: Number, default: null },
  max: { type: Number, default: null },
})

// A square drawing that scales with its width, so it leaves no empty bands.
const SIZE = 300
const MID = SIZE / 2
const RADIUS = MID - 44
const RINGS = [0.25, 0.5, 0.75, 1]
const LABEL = 78

const t = useKtUiText()
const locale = useChartLocale()
const at = ref(null)

const read = computed(() => readSeries(props.series, props.title, (n) => t("chat.chart.series", { n })))
const all = computed(() => read.value.series.map((s) => ({ ...s, data: numbers(s.data) })))
const full = computed(() => valueFormat(read.value.unit, locale.value))
const values = computed(() => all.value.flatMap((s) => s.data.filter(finite)))
const many = computed(() => all.value.some((s) => s.quiet))
const note = computed(() => (all.value.length === 1 && props.series[0]?.name && all.value[0].name !== props.title ? all.value[0].name : ""))
const legend = computed(() => {
  if (all.value.length < 2) return []
  const [first, ...rest] = all.value
  return many.value ? [first, { color: OTHERS_COLOR, name: t("chat.chart.others", { n: rest.length }) }] : all.value
})

const count = computed(() => Math.max(3, props.labels.length, ...all.value.map((s) => s.data.length)))
const low = computed(() => (finite(props.min) ? props.min : 0))
const high = computed(() => (finite(props.max) ? props.max : valueScale(values.value, { count: 5 }).high))

function polar(i, share) {
  const angle = -Math.PI / 2 + (i / count.value) * Math.PI * 2
  return [MID + Math.cos(angle) * RADIUS * share, MID + Math.sin(angle) * RADIUS * share]
}
const corners = (share) => Array.from({ length: count.value }, (_, i) => polar(i, share(i)))
const outline = (share) =>
  corners(share)
    .map((p) => p.join(","))
    .join(" ")

const axes = computed(() =>
  Array.from({ length: count.value }, (_, i) => {
    const [x, y] = polar(i, 1)
    const [lx, ly] = polar(i, 1.14)
    const anchor = Math.abs(lx - MID) < 4 ? "middle" : lx > MID ? "start" : "end"
    const label = String(toDisplay(props.labels[i] ?? ""))
    const wedge = `M${MID},${MID}L${polar(i - 0.5, 1.4).join(",")}L${polar(i, 1.4).join(",")}L${polar(i + 0.5, 1.4).join(",")}Z`
    return { x, y, lx, ly, anchor, label, wedge, short: fitText(label, anchor === "middle" ? 2 * LABEL : LABEL, 11) }
  }),
)
const shapes = computed(() =>
  all.value.map((s) => {
    const share = (i) => Math.min(1, Math.max(0, ((s.data[i] ?? low.value) - low.value) / (high.value - low.value || 1)))
    return { ...s, points: outline(share), corners: corners(share) }
  }),
)
const ordered = computed(() => [...shapes.value].sort((a, b) => b.quiet - a.quiet))

const tip = computed(() => {
  if (at.value === null) return null
  const axis = axes.value[at.value]
  const scale = props.height / SIZE
  const rows = all.value.slice(0, 8).map((s) => ({ color: s.color, name: s.name, value: full.value(s.data[at.value]) }))
  return { x: axis.x * scale, y: axis.y * scale, title: axis.label, rows, more: all.value.length > 8 ? t("chat.chart.more", { n: all.value.length - 8 }) : "" }
})

const table = () => ({
  head: ["", ...all.value.map((s) => s.name)],
  rows: axes.value.map((axis, i) => [axis.label, ...all.value.map((s) => full.value(s.data[i]))]),
})
</script>
