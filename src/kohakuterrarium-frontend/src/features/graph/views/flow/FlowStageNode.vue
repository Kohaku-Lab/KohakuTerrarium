<template>
  <div class="kt-graph-creature group relative h-full w-full rounded-lg border bg-white dark:bg-warm-900 transition-opacity" :class="[frameClass, c.status === 'away' ? 'kt-graph-creature--away' : '', data.dimmed ? 'opacity-25' : '', data.open ? 'is-open' : '']">
    <div class="kt-graph-head relative h-full flex rounded-[7px] overflow-hidden" :style="data.open ? { flexBasis: `${data.headHeight}px` } : null">
      <span class="w-1.5 shrink-0" :class="status.bar || status.dot" />
      <div class="flex-1 min-w-0 flex flex-col justify-center px-2.5">
        <div class="flex items-center gap-1.5 min-w-0">
          <StatusSign :creature="c" asks-only />
          <span data-words class="kt-graph-text-name font-semibold text-warm-800 dark:text-warm-100 truncate">{{ c.name }}</span>
          <GuestMark v-if="c.guest" data-words class="text-xs" />
          <span class="flex-1" />
          <button class="nodrag kt-graph-more" :title="t('graph.menu.more')" @click.stop="openMenu($event, id)"><span class="i-carbon-overflow-menu-horizontal" /></button>
        </div>
        <div class="flex items-center gap-1.5 kt-graph-text-line">
          <span v-if="c.privileged" data-words class="i-carbon-security text-xs text-iolite shrink-0" :title="t('graph.node.privileged')" />
          <span class="min-w-0 truncate"
            ><span data-words :class="status.text">{{ statusText(c) }}</span
            ><span data-soft class="text-warm-400"> · {{ nameOfModel(c.model) || c.configName }}</span></span
          >
          <span class="flex-1" />
          <FullBadge :creature="c" data-words />
          <SiteChip v-if="c.workNode || data.showHost" data-soft :node-id="c.workNode || c.hostId" always-show class="shrink-0" />
        </div>
        <div v-if="data.rooms?.length" class="flex items-center gap-1 min-w-0 mt-0.5 kt-graph-text-line" :title="`${t('graph.flow.roomHint')}\n${data.rooms.join(', ')}`">
          <span class="i-carbon-chat shrink-0 text-aquamarine-shadow dark:text-aquamarine-light" />
          <span v-for="r in data.rooms.slice(0, ROOMS)" :key="r" data-soft class="kt-graph-chiplet kt-graph-chiplet--listen">{{ r }}</span>
          <span v-if="data.rooms.length > ROOMS" data-soft class="shrink-0 text-warm-500">+{{ data.rooms.length - ROOMS }}</span>
        </div>
        <div v-if="data.inlets?.length || data.outlets?.length || data.wireChips?.length" class="flex items-center gap-1 min-w-0 mt-0.5 kt-graph-text-line" :title="t('graph.flow.privilegedChipHint')">
          <span class="i-carbon-security shrink-0 text-iolite" />
          <span v-for="r in data.inlets" :key="`in:${r}`" data-soft class="kt-graph-chiplet kt-graph-chiplet--control kt-graph-chiplet--full">↓ {{ r }}</span>
          <span v-for="r in data.outlets" :key="`out:${r}`" data-soft class="kt-graph-chiplet kt-graph-chiplet--control kt-graph-chiplet--full">↑ {{ r }}</span>
          <span v-for="w in data.wireChips" :key="w.id" data-soft class="kt-graph-chiplet kt-graph-chiplet--wire kt-graph-chiplet--full" :class="w.ping ? 'border-dashed' : ''" :title="w.ping ? t('graph.legend.ping') : t('graph.legend.wire')">{{ w.entering ? "←" : "→" }} {{ w.name }}</span>
        </div>
      </div>
    </div>
    <CardFigure :creature="c" :dimmed="!!data.dimmed" :open="!!data.open" />
    <OpenedNode v-if="data.open" :node-id="id" kind="creature" :item="c" />
    <Handle id="in" type="target" v-bind="placeOf('hear')" class="kt-graph-port kt-graph-port--send" />
    <Handle id="take" type="target" v-bind="placeOf('take')" class="kt-graph-port kt-graph-port--wire" />
    <Handle id="send" type="source" v-bind="placeOf('say')" class="kt-graph-port kt-graph-port--send" :title="t('graph.legend.sendPort')" />
    <Handle id="wire" type="source" v-bind="placeOf('give')" class="kt-graph-port kt-graph-port--wire" :title="t('graph.legend.wirePort')" />
  </div>
</template>

<script setup>
import { computed, inject } from "vue"
import { Handle, Position } from "@vue-flow/core"

import GuestMark from "@/design/marks/GuestMark.vue"
import SiteChip from "@/features/cluster/SiteChip.vue"
import StatusSign from "@/features/graph/canvas/nodes/StatusSign.vue"
import { ASKS_FRAME, asksUser, shownStatus, statusStyle } from "@/state/sessions/members/creatureStatus"
import { useStatusText } from "@/features/graph/useStatusText"
import OpenedNode from "@/features/graph/canvas/opened/OpenedNode.vue"
import CardFigure from "@/features/looks/graph/CardFigure.vue"
import FullBadge from "@/features/graph/team/FullBadge.vue"
import { useModelNames } from "@/features/models/inventory/useModelNames"
import { PORTS, portSide } from "@/features/graph/model/ports"
import { useI18n } from "@/platform/i18n/i18n"

const nameOfModel = useModelNames()
const props = defineProps({
  id: { type: String, required: true },
  data: { type: Object, required: true },
  selected: { type: Boolean, default: false },
})

/** Rooms named on a card; the others are counted. */
const ROOMS = 2

const { t } = useI18n()
const openMenu = inject("ktGraphMenu", () => {})
const c = computed(() => props.data.creature)
const statusText = useStatusText()
const status = computed(() => statusStyle(shownStatus(c.value)))
const SIDES = { left: Position.Left, right: Position.Right, top: Position.Top, bottom: Position.Bottom }

/** Side and place of a port (see model/ports.js) for its handle. */
function placeOf(port) {
  const direction = props.data.direction
  const { hear, take } = PORTS.stage
  const [at, side] = [`${PORTS.stage[port].at[direction]}px`, portSide("stage", port, direction)]
  const half = `${(take.at[direction] - hear.at[direction]) / 2 - 4}px`
  return { "data-port": port, "data-side": side, position: SIDES[side], style: { [direction === "down" ? "left" : "top"]: at, "--kt-port-half": half } }
}
const frameClass = computed(() => {
  if (props.selected) return "border-iolite ring-2 ring-iolite/40"
  if (props.data.lit) return "border-iolite/60"
  if (asksUser(c.value)) return ASKS_FRAME
  return "border-warm-200 dark:border-warm-700"
})
</script>
