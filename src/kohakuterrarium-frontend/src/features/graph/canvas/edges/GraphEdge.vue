<template>
  <g ref="lineEl" :class="[data.dimmed ? 'kt-graph-edge--dim' : '', data.lit ? 'kt-graph-edge--lit' : '']">
    <g :opacity="ported ? lineOpacity : undefined">
      <BaseEdge :id="id" :path="geometry.path" :marker-end="ported ? undefined : markerEnd" :marker-start="ported ? undefined : markerStart" :style="ported ? { ...strokeStyle, strokeOpacity: 1 } : strokeStyle" :interaction-width="16" />
      <path v-for="d in heads" :key="d" :d="d" :fill="color" />
    </g>
    <path v-if="pulsing" :key="data.pulseAt" :d="geometry.path" class="kt-graph-pulse-edge" :style="{ stroke: color }" fill="none" />
    <EdgeLabelRenderer v-if="label">
      <div class="nodrag nopan absolute pointer-events-none px-1.5 rounded kt-graph-text-line leading-4 font-mono whitespace-nowrap kt-graph-edge-label" :class="labelClass" :style="labelStyle">
        {{ label }}
      </div>
    </EdgeLabelRenderer>
  </g>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"
import { BaseEdge, EdgeLabelRenderer } from "@vue-flow/core"

import { useGlide } from "@/features/graph/canvas/edges/useGlide"
import { EDGE_COLOR } from "@/features/graph/graphTheme"
import { floatingPath, nodeBox } from "@/features/graph/model/layout/route/floating"
import { arrowHead, arrowSize, shapeOf } from "@/features/graph/model/layout/route/lines"
import { roundedPath, routeMidpoint } from "@/features/graph/model/layout/route/route"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  id: { type: String, required: true },
  sourceNode: { type: Object, required: true },
  targetNode: { type: Object, required: true },
  markerEnd: { type: String, default: undefined },
  markerStart: { type: String, default: undefined },
  selected: { type: Boolean, default: false },
  data: { type: Object, default: () => ({}) },
})

const { t } = useI18n()

// In SVG the attribute is lower case; Vue Flow writes "tabIndex", which no browser takes.
const lineEl = ref(null)
onMounted(() => {
  const own = lineEl.value.closest(".vue-flow__edge")
  own?.setAttribute("tabindex", "0")
  own?.removeAttribute("aria-roledescription")
})

const PULSE_MS = 900
const STRAIGHT_WIDTH = 5

// A line between two ports, by its style: right-angled, straight or curved.
const ported = computed(() => !!props.data.ports)
const isStraight = computed(() => ported.value && props.data.line === "straight")

const course = useGlide(
  () => props.data.points,
  () => props.data.direction,
)

const geometry = computed(() => {
  const { ports, line, direction, labelPos } = props.data
  const points = course.value
  if (ported.value) return shapeOf(line, ports, points, direction, labelPos)
  if (points?.length > 1) {
    const mid = labelPos || routeMidpoint(points)
    return { path: roundedPath(points), labelX: mid.x, labelY: mid.y }
  }
  return floatingPath(nodeBox(props.sourceNode), nodeBox(props.targetNode), props.data.bend || 0)
})

const color = computed(() => {
  if (props.selected) return EDGE_COLOR.focus
  if (props.data.control && props.data.kind === "channel") return EDGE_COLOR.control
  return EDGE_COLOR[props.data.kind] || EDGE_COLOR.channel
})

const strokeStyle = computed(() => {
  const kind = props.data.kind
  const emphasis = props.selected || props.data.lit
  const width = isStraight.value ? STRAIGHT_WIDTH : kind === "wire" ? 2.25 : 1.5
  const base = {
    stroke: color.value,
    strokeWidth: emphasis ? width + 1 : width,
    strokeOpacity: emphasis ? 1 : isStraight.value ? 0.7 : kind === "wire" ? 0.85 : 0.45,
    ...(isStraight.value ? { strokeLinecap: "round" } : {}),
  }
  // Channel links are always solid; dashes mean a ping wire (alone or folded into an arrow), dots lineage, dash-dots a direct link.
  if (kind === "lineage") return { ...base, strokeDasharray: "2 5", strokeWidth: 1.5 }
  if (kind === "direct") return { ...base, strokeDasharray: isStraight.value ? "18 10 1 10" : "9 3 2 3", strokeOpacity: emphasis ? 1 : 0.75 }
  const style = { ...base }
  if (kind === "authority") Object.assign(style, { strokeWidth: emphasis ? 2.5 : 1.5, strokeOpacity: emphasis ? 1 : 0.8 })
  if (props.data.control && kind === "channel" && !emphasis) style.strokeOpacity = 0.7
  if (props.data.back && !emphasis) style.strokeOpacity = 0.3
  if ((kind === "wire" && props.data.withContent === false) || props.data.ping) style.strokeDasharray = "8 5"
  if (isStraight.value && style.strokeDasharray) return { ...style, strokeDasharray: "14 9" }
  if (props.data.count > 1) style.strokeWidth = Math.min(base.strokeWidth + props.data.count * 0.5, 6)
  return style
})

const lineOpacity = computed(() => strokeStyle.value.strokeOpacity)

// The heads end at the rim of the port, so the port does not hide them.
const heads = computed(() => {
  if (!ported.value || props.data.kind === "lineage") return []
  const size = arrowSize(strokeStyle.value.strokeWidth)
  const [from, to] = props.data.ports
  const { leaving, entering } = geometry.value
  const drawn = [arrowHead(to, entering, size)]
  if (props.data.mode === "both") drawn.push(arrowHead(from, leaving, size))
  return drawn
})

const label = computed(() => {
  const d = props.data
  if (d.label) return d.label
  if (d.count > 1) return `×${d.count}`
  if (!(props.selected || d.lit) || d.told) return ""
  if (d.kind === "wire") return [t("graph.edge.kind.wire"), d.prompt ? t("graph.edge.prompt") : d.withContent === false && t("graph.edge.ping")].filter(Boolean).join(" · ")
  if (d.kind === "via") return d.labels?.join(", ") || d.channelName || ""
  if (d.kind === "direct") return t("graph.edge.kind.direct")
  return ""
})

const labelClass = computed(() => {
  if (props.selected) return "text-iolite"
  if (props.data.kind === "wire") return "text-sapphire dark:text-sapphire-light"
  if (props.data.kind === "direct") return "text-sage-ink"
  if (props.data.control) return "text-iolite dark:text-iolite-light"
  return "text-aquamarine-shadow dark:text-aquamarine-light"
})

const labelStyle = computed(() => ({
  transform: `translate(-50%, -50%) translate(${geometry.value.labelX}px, ${geometry.value.labelY}px)`,
}))

const pulsing = ref(false)
let timer = null
watch(
  () => props.data.pulseAt,
  (at) => {
    if (!at || Date.now() - at > PULSE_MS) return
    pulsing.value = true
    clearTimeout(timer)
    timer = setTimeout(() => (pulsing.value = false), PULSE_MS)
  },
)
onBeforeUnmount(() => clearTimeout(timer))
</script>
