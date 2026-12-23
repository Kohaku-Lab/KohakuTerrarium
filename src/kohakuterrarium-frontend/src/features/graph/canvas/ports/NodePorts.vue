<template>
  <div class="kt-graph-ports">
    <button v-for="(p, port) in PORTS[kind]" :key="port" type="button" class="kt-graph-port nodrag nopan" :class="[p.form === 'diamond' ? 'kt-graph-port--wire' : 'kt-graph-port--send', look(port)]" :style="{ left: p.side === 'left' ? 0 : '100%', top: `${p.y}px` }" :aria-label="`${name}: ${t(`graph.port.${port}`)}`" :data-port="port" @pointerdown="pull?.onPress($event, nodeId, port)" @pointerenter="pull?.aim(nodeId, port)" @pointerleave="pull?.aim(nodeId, null)" @focus="pull?.aim(nodeId, port)" @blur="pull?.aim(nodeId, null)" @mousedown.stop @touchstart.stop @click.stop @dblclick.stop @keydown.enter.stop.prevent="pull?.pick(nodeId, port)" @keydown.space.stop.prevent="pull?.pick(nodeId, port)">
      <span class="kt-graph-port-word" :class="p.side === 'left' ? 'kt-graph-port-word--left' : ''" aria-hidden="true">{{ t(`graph.port.${port}`) }}</span>
    </button>
  </div>
</template>

<script setup>
import { inject } from "vue"

import { PORTS } from "@/features/graph/model/ports"
import { useI18n } from "@/platform/i18n/i18n"

/** The ports on the edges of a node, each with the words for what goes through it. */
const props = defineProps({
  nodeId: { type: String, required: true },
  kind: { type: String, required: true },
  name: { type: String, required: true },
})

const { t } = useI18n()
const pull = inject("ktPortPull", null)

function look(port) {
  const state = pull?.state
  if (!state?.from) return ""
  if (state.to?.node.id === props.nodeId && state.to.port === port) return "is-snapped"
  if (state.targets.get(props.nodeId) === port) return "is-target"
  if (state.from.node.id === props.nodeId && state.from.port === port) return "is-source"
  return "is-off"
}
</script>
