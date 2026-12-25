<template>
  <!-- Bars, stacked bars, lines, areas and points on one value axis. -->
  <ChartFrame :kind="kind" :title="title" :note="note" :legend="legend" :dots="kind !== 'line'" :empty="!values.length" :values="table">
    <div :ref="setBox" class="ktui-chart-box" tabindex="0" role="group" :aria-label="spoken" v-on="events">
      <svg :width="width" :height="fullHeight" aria-hidden="true" class="ktui-chart-svg">
        <g v-for="tick in valueTicks" :key="`v${tick.v}`">
          <path :d="tick.line" class="ktui-chart-rule" :class="{ 'ktui-chart-zero': tick.v === 0 }" />
          <text :x="tick.x" :y="tick.y" :text-anchor="tick.anchor" class="ktui-chart-tick" data-test="ktui-chart-value-tick">{{ tick.text }}</text>
        </g>
        <path v-if="band" :d="band" class="ktui-chart-band" />
        <text v-for="tick in placeTicks" :key="`p${tick.i}`" :x="tick.x" :y="tick.y" :text-anchor="tick.anchor" class="ktui-chart-tick ktui-chart-place" data-test="ktui-chart-place">{{ tick.text }}</text>

        <template v-if="isBar">
          <path v-for="bar in bars" :key="bar.key" :d="bar.d" :fill="bar.color" class="ktui-chart-mark" :data-series="bar.s" />
          <text v-for="label in barLabels" :key="`b${label.i}`" :x="label.x" :y="label.y" :text-anchor="label.anchor" class="ktui-chart-value">{{ label.text }}</text>
        </template>
        <template v-else-if="kind === 'scatter'">
          <circle v-for="dot in dots" :key="dot.key" :cx="dot.x" :cy="dot.y" :r="at && dot.s === at.s && dot.i === at.i ? 6 : 4" :fill="dot.color" class="ktui-chart-mark ktui-chart-dot" />
        </template>
        <template v-else>
          <g v-for="s in drawn" :key="s.key" :data-series="s.key">
            <path v-if="kind === 'area' && !s.quiet" :d="areaPath(s.points, yOf(0))" :fill="s.color" class="ktui-chart-area" />
            <path :d="linePath(s.points)" :stroke="s.color" class="ktui-chart-mark ktui-chart-line" :class="{ 'ktui-chart-quiet': s.quiet }" />
            <circle v-for="(p, i) in ends(s)" :key="i" :cx="p[0]" :cy="p[1]" r="4" :fill="s.color" class="ktui-chart-dot" />
          </g>
          <path v-if="at" :d="`M${xOf(at.i)},${top}V${bottom}`" class="ktui-chart-cross" />
          <circle v-for="p in readPoints" :key="`r${p.key}`" :cx="p.x" :cy="p.y" r="4.5" :fill="p.color" class="ktui-chart-dot" />
          <text v-for="(label, i) in endLabels" :key="`e${i}`" :x="right + 4" :y="label.y" dominant-baseline="central" class="ktui-chart-end" data-test="ktui-chart-end">{{ label.text }}</text>
        </template>
      </svg>
      <ChartTip v-if="tip" :tip="tip" :width="width" />
    </div>
  </ChartFrame>
</template>

<script setup>
import { computed } from "vue"

import { toDisplay } from "@/features/chat/widgets/ktui/live/expr.js"
import { useKtUiText } from "@/features/chat/widgets/ktui/elements/text.js"
import ChartFrame from "./ChartFrame.vue"
import ChartTip from "./ChartTip.vue"
import { areaPath, barPath, linePath, lonePoints, spreadLabels } from "./geometry.js"
import { useChartPointer } from "./pointer.js"
import { axisFormat, finite, fitText, niceStep, splitUnit, textWidth, unitOnTicks, valueFormat, valueScale } from "./scale.js"
import { OTHERS_COLOR, foldStack, numbers, readSeries, stackSegments } from "./series.js"
import { useChartBox } from "./useChartBox.js"
import { useChartLocale } from "./useChartLocale.js"

const props = defineProps({
  kind: { type: String, required: true },
  labels: { type: Array, default: () => [] },
  series: { type: Array, default: () => [] },
  title: { type: String, default: "" },
  height: { type: Number, default: 200 },
})

const FONT = 11
const EDGE = 8
const LABEL_GAP = 12
const FOOT = 22
const BAR = { max: 24, gap: 2, share: 0.72 }
const MAX_LABEL = 120
// Up to this many bars get their value written on them, or their long names beside them.
const FEW = 12
// Names shorter than this stay under upright bars, where some may be left out.
const SHORT_NAME = 28
// The line a name takes above its bar when it has no room beside it.
const NAME_LINE = 16
const TIP_ROWS = 8

const t = useKtUiText()
const locale = useChartLocale()
const { box, width } = useChartBox()

const isBar = computed(() => props.kind === "bar" || props.kind === "stacked")
const isScatter = computed(() => props.kind === "scatter")
const read = computed(() => readSeries(props.series, props.title, (n) => t("chat.chart.series", { n })))
const unit = computed(() => read.value.unit)
const all = computed(() => read.value.series.map((s) => ({ ...s, data: isScatter.value ? s.data : numbers(s.data) })))
const many = computed(() => props.kind !== "stacked" && all.value.some((s) => s.quiet))
const shown = computed(() => (props.kind === "stacked" ? foldStack(all.value, (n) => t("chat.chart.others", { n })) : all.value))
const names = computed(() => props.labels.map((label) => String(toDisplay(label) ?? "")))
const count = computed(() => (isScatter.value ? pointsOf.value.length : Math.max(names.value.length, ...shown.value.map((s) => s.data.length), 0)))

const pointsOf = computed(() => all.value.flatMap((s, si) => s.data.flatMap((p, i) => (Array.isArray(p) && finite(p[0]) && finite(p[1]) ? [{ s: si, n: i, vx: p[0], vy: p[1], color: s.color }] : []))))
const segments = computed(() => (props.kind === "stacked" ? stackSegments(shown.value, count.value) : []))
const values = computed(() => {
  if (isScatter.value) return pointsOf.value.map((p) => p.vy)
  if (props.kind === "stacked") return segments.value.flatMap((s) => s.flatMap((part) => (part ? [part[1]] : [])))
  return all.value.flatMap((s) => s.data.filter(finite))
})

const full = computed(() => valueFormat(unit.value, locale.value))
const note = computed(() => {
  const only = all.value.length === 1 && props.series[0]?.name ? all.value[0].name : ""
  const fresh = unit.value && splitUnit(props.title).unit !== unit.value && !unitOnTicks(unit.value) ? unit.value : ""
  return [only === props.title ? "" : only, fresh].filter(Boolean).join(" · ")
})
const spoken = computed(() => props.title || note.value || t("chat.chart.name"))

// Few bars with long names lie down, so that every name can be read; dates and numbers stay in a row.
const widestName = computed(() => Math.max(0, ...names.value.map((name) => textWidth(name, FONT))))
const flat = computed(() => isBar.value && count.value <= FEW && !names.value.every((name) => /^\d/.test(name)) && widestName.value > SHORT_NAME && widestName.value > (width.value - 40) / Math.max(1, count.value) - EDGE)
const group = computed(() => (props.kind === "stacked" ? 1 : Math.max(1, shown.value.length)))
const above = computed(() => flat.value && widestName.value > width.value * 0.38)
const fullHeight = computed(() => {
  if (!flat.value) return Math.max(80, props.height)
  return Math.max(props.height, count.value * (group.value * 18 + 14 + (above.value ? NAME_LINE : 0)) + FOOT)
})

const scale = computed(() =>
  valueScale(values.value, {
    fromData: props.kind === "line" || isScatter.value,
    count: Math.max(2, Math.round(flat.value ? (width.value - left.value) / 90 : fullHeight.value / 48)),
  }),
)
const axisText = computed(() => axisFormat(scale.value, unit.value, locale.value))
const writeValues = computed(() => {
  if (!isBar.value || all.value.length !== 1 || count.value > FEW) return false
  const room = (width.value - 40) / Math.max(1, count.value) - 4
  return flat.value || values.value.every((v) => textWidth(full.value(v), FONT) <= room)
})
const widestValue = computed(() => (writeValues.value ? Math.max(...values.value.map((v) => textWidth(full.value(v), FONT))) + EDGE : 0))

const nameRoom = computed(() => (above.value ? 0 : widestName.value + EDGE))
const left = computed(() => {
  if (flat.value) return nameRoom.value + (values.value.some((v) => v < 0) ? widestValue.value : 0)
  return Math.max(...scale.value.ticks.map((v) => textWidth(axisText.value(v), FONT))) + EDGE + 2
})
const top = computed(() => (writeValues.value && !flat.value ? 18 : EDGE))
const bottom = computed(() => fullHeight.value - FOOT - (writeValues.value && !flat.value && values.value.some((v) => v < 0) ? 14 : 0))

// Series are named at the end of their lines where these ends stand apart; a legend names them otherwise.
const endNames = computed(() => {
  if (props.kind !== "line" && props.kind !== "area") return null
  const wanted = shown.value.filter((s) => !s.quiet && s.data.some(finite))
  if (shown.value.length < 2 || width.value < 420) return null
  const room = Math.min(MAX_LABEL, Math.max(...wanted.map((s) => textWidth(s.name, FONT))))
  const at = spreadLabels(
    wanted.map((s) => yOf(s.data.findLast(finite))),
    { gap: 14, low: top.value, high: bottom.value, reach: 9 },
  )
  return at && { room, labels: wanted.map((s, i) => ({ y: at[i], text: fitText(s.name, MAX_LABEL, FONT) })) }
})
const endLabels = computed(() => endNames.value?.labels ?? [])
const right = computed(() => width.value - (endNames.value ? endNames.value.room + 8 : flat.value ? Math.max(EDGE, widestValue.value) : EDGE))

const legend = computed(() => {
  if (shown.value.length < 2) return []
  if (many.value) {
    const others = { color: OTHERS_COLOR, name: t("chat.chart.others", { n: all.value.length - 1 }) }
    return [{ color: all.value[0].color, name: all.value[0].name }, others]
  }
  return endNames.value ? [] : shown.value.map((s) => ({ color: s.color, name: s.name }))
})

function along(v) {
  const share = (v - scale.value.low) / (scale.value.high - scale.value.low)
  return flat.value ? left.value + share * (right.value - left.value) : bottom.value - share * (bottom.value - top.value)
}
const yOf = along

// Places along the other axis: a slot per category for bars, evenly spread points for lines.
const xScale = computed(() =>
  isScatter.value
    ? valueScale(
        pointsOf.value.map((p) => p.vx),
        { fromData: true, count: Math.max(2, Math.round(width.value / 110)) },
      )
    : null,
)
const slot = computed(() => (flat.value ? fullHeight.value - FOOT : right.value - left.value) / Math.max(1, count.value))
const inset = computed(() => Math.min(isScatter.value ? 16 : 8, (right.value - left.value) / 10))
const spread = (share) => left.value + inset.value + share * (right.value - left.value - 2 * inset.value)
function xOf(i) {
  if (isBar.value) return (flat.value ? 0 : left.value) + (i + 0.5) * slot.value + (above.value ? NAME_LINE / 2 : 0)
  return spread(count.value > 1 ? i / (count.value - 1) : 0.5)
}
const xOfValue = (v) => spread((v - xScale.value.low) / (xScale.value.high - xScale.value.low))

const valueTicks = computed(() =>
  scale.value.ticks.map((v) => {
    const at = Math.round(along(v)) + 0.5
    const text = axisText.value(v)
    const x = Math.max(textWidth(text, FONT) / 2, at)
    if (flat.value) return { v, text, line: `M${at},0V${fullHeight.value - FOOT}`, x, y: fullHeight.value - 6, anchor: "middle" }
    return { v, text, line: `M${left.value},${at}H${right.value}`, x: left.value - EDGE, y: at + 4, anchor: "end" }
  }),
)

const placeTicks = computed(() => {
  const y = fullHeight.value - 5
  if (isScatter.value) {
    const write = axisFormat(xScale.value, "", locale.value)
    return xScale.value.ticks.map((v, i) => ({ i, x: xOfValue(v), y, text: write(v), anchor: "middle" }))
  }
  if (above.value) return names.value.map((name, i) => ({ i, x: 0, y: barStart(i, 0) - 6, text: fitText(name, width.value, FONT), anchor: "start" }))
  if (flat.value) return names.value.map((name, i) => ({ i, x: nameRoom.value - EDGE, y: xOf(i) + 4, text: name, anchor: "end" }))
  const per = isBar.value ? slot.value : (xOf(count.value - 1) - xOf(0)) / Math.max(1, count.value - 1) || width.value
  const longest = Math.min(widestName.value, MAX_LABEL)
  const fewest = Math.max(1, Math.ceil((longest + LABEL_GAP) / per))
  const step = fewest > 6 ? niceStep(fewest, 1) : fewest
  return names.value.flatMap((name, i) => {
    if (i % step) return []
    const text = fitText(name, MAX_LABEL, FONT)
    const half = textWidth(text, FONT) / 2
    const x = Math.max(half, Math.min(width.value - half, xOf(i)))
    return [{ i, x, y, text, anchor: "middle" }]
  })
})

const thick = computed(() => {
  const gap = (group.value - 1) * BAR.gap
  const size = Math.min(BAR.max, ((slot.value - (above.value ? NAME_LINE : 0)) * BAR.share - gap) / group.value)
  return size >= 3 ? { size, gap: BAR.gap } : { size: Math.max(0.75, (slot.value * 0.8) / group.value), gap: 0 }
})
const barStart = (i, s) => xOf(i) - (group.value * thick.value.size + (group.value - 1) * thick.value.gap) / 2 + s * (thick.value.size + thick.value.gap)

const bars = computed(() => {
  if (!isBar.value) return []
  const size = thick.value.size
  if (props.kind === "bar") return shown.value.flatMap((s, si) => s.data.flatMap((v, i) => (finite(v) && v !== 0 ? [{ key: `${si}-${i}`, s: si, color: s.color, d: barPath({ at: barStart(i, si), size, from: along(0), to: along(v), flat: flat.value }) }] : [])))
  const isEnd = (part, i) => segments.value.every((s) => !s[i] || s[i][1] * part[1] < 0 || Math.abs(s[i][1]) <= Math.abs(part[1]))
  return shown.value.flatMap((s, si) =>
    segments.value[si].flatMap((part, i) => {
      if (!part) return []
      let [from, to] = part.map(along)
      // The gap between two parts is taken from the upper one, so the total stays exact.
      if (part[0] !== 0 && Math.abs(to - from) > 2 * BAR.gap) from += Math.sign(to - from) * BAR.gap
      return [{ key: `${si}-${i}`, s: si, color: s.color, d: barPath({ at: barStart(i, 0), size, from, to, round: isEnd(part, i), flat: flat.value }) }]
    }),
  )
})
const barLabels = computed(() => {
  if (!writeValues.value) return []
  return all.value[0].data.flatMap((v, i) => {
    if (!finite(v)) return []
    const end = along(v)
    const text = full.value(v)
    if (flat.value) return [{ i, text, x: end + (v < 0 ? -6 : 6), y: xOf(i) + 4, anchor: v < 0 ? "end" : "start" }]
    return [{ i, text, x: xOf(i), y: v < 0 ? end + 14 : end - 6, anchor: "middle" }]
  })
})

const dots = computed(() => (isScatter.value ? pointsOf.value.map((p, i) => ({ key: i, i, s: p.s, x: xOfValue(p.vx), y: yOf(p.vy), color: p.color })) : []))

const pick = (x, y) => {
  if (!count.value) return null
  if (isScatter.value) {
    let best = null
    for (const dot of dots.value) {
      const far = Math.hypot(dot.x - x, dot.y - y)
      if (far <= 24 && (!best || far < best.far)) best = { i: dot.i, s: dot.s, far }
    }
    return best
  }
  const last = count.value - 1
  if (isBar.value) {
    const place = flat.value ? y : x - left.value
    const i = Math.min(last, Math.max(0, Math.floor(place / slot.value)))
    return { i, s: barAt(i, flat.value ? y : x, flat.value ? x : y) }
  }
  const step = last ? (xOf(last) - xOf(0)) / last : 1
  const i = Math.min(last, Math.max(0, Math.round((x - xOf(0)) / step)))
  const far = shown.value.map((s) => (finite(s.data[i]) ? Math.abs(yOf(s.data[i]) - y) : Infinity))
  return { i, s: far.indexOf(Math.min(...far)) }
}
/** The bar of category `i` under a point: by its side of the group, or the stacked part it lies on. */
function barAt(i, across, value) {
  if (props.kind === "bar") return Math.min(group.value - 1, Math.max(0, Math.floor((across - barStart(i, 0)) / (thick.value.size + thick.value.gap))))
  const s = segments.value.findIndex((parts) => {
    const ends = parts[i]?.map(along)
    return ends && value >= Math.min(...ends) && value <= Math.max(...ends)
  })
  return Math.max(0, s)
}

const { at, root, events } = useChartPointer({ pick, count, seriesCount: computed(() => shown.value.length) })
const setBox = (el) => {
  box.value = el
  root.value = el
}

// The quiet lines lie under the highlighted one, and the one being read lies over them in text colour.
const drawn = computed(() => {
  if (isBar.value || isScatter.value) return []
  const lines = shown.value.map((s, i) => ({
    ...s,
    color: s.quiet && at.value?.s === i ? "var(--kg-text-2)" : s.color,
    points: s.data.map((v, n) => (finite(v) ? [xOf(n), yOf(v)] : null)),
  }))
  const rank = (s) => (at.value?.s === s.key ? 1 : s.quiet ? 0 : 2)
  return many.value ? [...lines].sort((a, b) => rank(a) - rank(b)) : lines
})
/** Points of a line that need a dot: those without neighbours, and the last one it is named at. */
function ends(s) {
  const lone = lonePoints(s.points)
  if (s.quiet || at.value) return lone
  const last = s.points.findLast(Boolean)
  return last && !lone.includes(last) ? [...lone, last] : lone
}

const band = computed(() => {
  if (!isBar.value || !at.value) return ""
  const from = (flat.value ? 0 : left.value) + at.value.i * slot.value
  return flat.value ? `M0,${from}H${width.value}v${slot.value}H0Z` : `M${from},${top.value}h${slot.value}V${bottom.value}h${-slot.value}Z`
})

/** The series a readout lists: all, or with many the highlighted and the nearest first. */
const listed = computed(() => {
  const order = shown.value.map((_, i) => i).filter((i) => finite(shown.value[i].data[at.value?.i]))
  if (!many.value) return order
  const first = [...new Set([0, at.value?.s])].filter((i) => order.includes(i))
  return [...first, ...order.filter((i) => !first.includes(i))].slice(0, TIP_ROWS)
})
const readPoints = computed(() => {
  if (!at.value || isBar.value || isScatter.value) return []
  const wanted = many.value ? [...new Set([0, at.value.s])] : listed.value
  return wanted.flatMap((s) => {
    const v = shown.value[s]?.data[at.value.i]
    return finite(v) ? [{ key: s, x: xOf(at.value.i), y: yOf(v), color: s && many.value ? "var(--kg-text-2)" : shown.value[s].color }] : []
  })
})

const tip = computed(() => {
  if (!at.value) return null
  if (isScatter.value) {
    const dot = dots.value[at.value.i]
    const p = pointsOf.value[at.value.i]
    if (!dot) return null
    const named = typeof props.labels[p.n] === "string" ? names.value[p.n] : ""
    const plain = valueFormat("", locale.value)
    return { x: dot.x, y: Math.min(dot.y, fullHeight.value - 60), title: named, rows: [{ color: dot.color, name: all.value[p.s].name, value: `${plain(p.vx)}, ${full.value(p.vy)}`, on: true }] }
  }
  const i = at.value.i
  const rows = listed.value.map((s) => ({ color: shown.value[s].color, name: shown.value[s].name, value: full.value(shown.value[s].data[i]), on: listed.value.length > 1 && s === at.value.s }))
  if (!rows.length) rows.push({ color: "", name: "", value: "–" })
  const hidden = shown.value.length - rows.length
  const more = many.value && hidden > 0 ? t("chat.chart.more", { n: hidden }) : ""
  return { x: flat.value ? width.value / 2 : xOf(i), y: flat.value ? Math.max(0, xOf(i) + slot.value / 2) : top.value, title: names.value[i] ?? String(i + 1), rows, more }
})

function table() {
  if (isScatter.value)
    return {
      head: [t("chat.chart.seriesHead"), "x", unit.value ? `y (${unit.value})` : "y"],
      rows: pointsOf.value.map((p) => [all.value[p.s].name, valueFormat("", locale.value)(p.vx), full.value(p.vy)]),
    }
  return {
    head: ["", ...all.value.map((s) => s.name)],
    rows: Array.from({ length: count.value }, (_, i) => [names.value[i] ?? String(i + 1), ...all.value.map((s) => full.value(s.data[i]))]),
  }
}
</script>
