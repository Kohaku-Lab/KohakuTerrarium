<template>
  <div class="kt-graph-ports">
    <button v-for="(p, port) in PORTS[kind]" :key="port" type="button" class="kt-graph-port nodrag nopan" :class="[p.form === 'diamond' ? 'kt-graph-port--wire' : 'kt-graph-port--send', look(port)]" :style="placeOf(p)" :aria-label="`${name}: ${t(`graph.port.${port}`)}`" :data-port="port" :data-control="port === 'give' ? `graph.port:${name}` : null" :data-side="portSide(kind, port, direction)" @pointerdown="pull?.onPress($event, nodeId, port)" @pointerenter="pull?.aim(nodeId, port)" @pointerleave="pull?.aim(nodeId, null)" @focus="pull?.aim(nodeId, port)" @blur="pull?.aim(nodeId, null)" @mousedown.stop @touchstart.stop @click.stop @dblclick.stop @keydown.enter.stop.prevent="pull?.pick(nodeId, port)" @keydown.space.stop.prevent="pull?.pick(nodeId, port)">
      <span class="kt-graph-port-word" :class="`kt-graph-port-word--${portSide(kind, port, direction)}`" aria-hidden="true">{{ t(`graph.port.${port}`) }}</span>
    </button>
  </div>
</template>

<script setup>
import { inject } from "vue"

import { PORTS, portSide } from "@/features/graph/model/ports"
import { useI18n } from "@/platform/i18n/i18n"

/** The ports on the edges of a node, each with the words for what goes through it. */
const props = defineProps({
  nodeId: { type: String, required: true },
  kind: { type: String, required: true },
  name: { type: String, required: true },
  /** The port the line under the pointer ends at. */
  lit: { type: String, default: "" },
  direction: { type: String, default: "right" },
})

const { t } = useI18n()
const pull = inject("ktPortPull", null)

function placeOf({ out, at }) {
  const edge = out ? "100%" : 0
  return props.direction === "down" ? { left: `${at.down}px`, top: edge } : { left: edge, top: `${at.right}px` }
}

function look(port) {
  const state = pull?.state
  if (!state?.from) return props.lit === port ? "is-lit" : ""
  if (state.to?.node.id === props.nodeId && state.to.port === port) return "is-snapped"
  if (state.targets.get(props.nodeId) === port) return "is-target"
  if (state.from.node.id === props.nodeId && state.from.port === port) return "is-source"
  return "is-off"
}
</script>
