<template>
  <div class="kt-graph-channel group relative h-full w-full rounded-full transition-opacity duration-150" :class="[frameClass, data.dimmed ? 'opacity-25' : '', pulsing ? 'kt-graph-pulse-node' : '', data.open ? 'is-open' : '']" :title="data.open ? undefined : tooltip">
    <NodePorts :node-id="id" kind="channel" :name="ch.name" :direction="data.direction" :lit="data.litPort" />
    <div class="kt-graph-head h-full flex items-center gap-1.5 pl-3 pr-2">
      <span class="i-carbon-flow-stream shrink-0" :class="lod === 'far' ? 'text-lg' : 'text-sm'" />
      <span data-words class="font-mono font-semibold truncate" :class="lod === 'far' ? 'text-xl' : 'text-xs'">{{ ch.name }}</span>
      <span v-if="ch.closed && lod !== 'far'" class="i-carbon-locked kt-graph-text-line opacity-80 shrink-0" :title="t('graph.team.closed')" />
      <span class="flex-1" />
      <GraphSlots v-if="lod !== 'far'" variant="badge" kind="channel" :item="ch" />
      <span v-if="lod !== 'far' && ch.messageCount" class="kt-graph-text-line font-mono opacity-80 shrink-0" :title="t('graph.channel.summary', { senders: ch.senders.length, listeners: ch.listeners.length, messages: ch.messageCount })">{{ ch.messageCount }}</span>
      <button v-if="lod !== 'far'" class="nodrag kt-tap-around kt-graph-more kt-graph-more--on-fill" :title="t('graph.menu.more')" @click.stop="openMenu($event, id)"><span class="i-carbon-overflow-menu-horizontal" /></button>
    </div>
    <OpenedNode v-if="data.open" class="kt-graph-channel-body" :node-id="id" kind="channel" :item="ch" />
  </div>
</template>

<script setup>
import { computed, inject, onBeforeUnmount, ref, watch } from "vue"

import NodePorts from "@/features/graph/canvas/ports/NodePorts.vue"
import OpenedNode from "@/features/graph/canvas/opened/OpenedNode.vue"
import { useOwnFlow } from "@/design/dom/ownFlow"
import { lodForZoom } from "@/features/graph/graphTheme"
import GraphSlots from "@/ext/kinds/graph/GraphSlots.vue"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  id: { type: String, required: true },
  data: { type: Object, required: true },
  selected: { type: Boolean, default: false },
})

const PULSE_MS = 700

const { t } = useI18n()
const { viewport } = useOwnFlow()
const openMenu = inject("ktGraphMenu", () => {})

const ch = computed(() => props.data.channel)
const lod = computed(() => lodForZoom(viewport.value.zoom))

const frameClass = computed(() => {
  if (props.selected) return "kt-graph-channel--selected"
  if (props.data.lit) return "kt-graph-channel--lit"
  return ""
})

const tooltip = computed(() => {
  const last = props.data.lastMessage
  const head = `${ch.value.name} · ${t("graph.channel.members", { senders: ch.value.senders.length, listeners: ch.value.listeners.length })}`
  return last ? `${head}\n${last.sender}: ${last.preview}` : head
})

const pulsing = ref(false)
let timer = null
watch(
  () => props.data.pulseAt,
  (at) => {
    if (!at || Date.now() - at > PULSE_MS) return
    pulsing.value = false
    requestAnimationFrame(() => {
      pulsing.value = true
      clearTimeout(timer)
      timer = setTimeout(() => (pulsing.value = false), PULSE_MS)
    })
  },
)
onBeforeUnmount(() => clearTimeout(timer))
</script>
