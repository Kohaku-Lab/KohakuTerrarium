<template>
  <div class="kt-graph-creature group relative h-full w-full rounded-xl border bg-white dark:bg-warm-900 transition-opacity" :class="[frameClass, c.status === 'away' ? 'kt-graph-creature--away' : '', data.dimmed ? 'opacity-25' : '', data.open ? 'is-open' : '']">
    <div class="kt-graph-head relative h-full flex flex-col gap-1.5 px-3 py-2" :style="data.open ? { flexBasis: `${data.headHeight}px` } : null">
      <Handle id="in" type="target" :position="Position.Top" class="kt-graph-port kt-graph-port--hidden" :connectable="false" />
      <Handle id="out" type="source" :position="Position.Bottom" class="kt-graph-port kt-graph-port--hidden" :connectable="false" />
      <div class="flex items-center gap-1.5 min-w-0">
        <StatusSign :creature="c" />
        <span data-words class="kt-graph-text-name font-semibold text-warm-800 dark:text-warm-100 truncate">{{ c.name }}</span>
        <span v-if="c.privileged" data-words class="kt-graph-text-line px-1.5 rounded-full bg-iolite/12 text-iolite shrink-0 flex items-center gap-0.5"><span class="i-carbon-security" />{{ t("graph.tiers.privileged") }}</span>
        <GuestMark v-if="c.guest" data-words class="text-xs" />
        <span class="flex-1" />
        <SiteChip v-if="c.workNode || data.showHost" data-soft :node-id="c.workNode || c.hostId" always-show class="shrink-0" />
        <button class="nodrag kt-graph-more" :title="t('graph.menu.more')" @click.stop="openMenu($event, id)"><span class="i-carbon-overflow-menu-horizontal" /></button>
      </div>
      <div class="flex items-center gap-1.5 kt-graph-text-line -mt-1">
        <span class="min-w-0 truncate"
          ><span data-words :class="status.text">{{ statusText(c) }}</span
          ><span data-soft class="text-warm-400"> · {{ nameOfModel(c.model) || c.configName }}</span></span
        >
        <FullBadge :creature="c" data-words class="ml-auto" />
      </div>
      <div class="grid grid-cols-[max-content_minmax(0,1fr)] items-center gap-x-3 gap-y-1.5 kt-graph-text-line">
        <template v-for="row in rows" :key="row.key">
          <span data-soft class="whitespace-nowrap text-warm-400" :title="row.hint">{{ row.label }}</span>
          <div class="flex items-center gap-1 min-w-0">
            <button v-for="chip in row.chips.slice(0, 3)" :key="chip.key" data-soft class="nodrag kt-graph-chiplet" :class="chip.cls" :title="chip.title" @click.stop="select(chip, $event)">{{ chip.text }}</button>
            <span v-if="row.chips.length > 3" data-soft class="text-warm-400 shrink-0">+{{ row.chips.length - 3 }}</span>
            <span v-if="!row.chips.length" data-soft class="text-warm-300 dark:text-warm-600">—</span>
          </div>
        </template>
      </div>
    </div>
    <CardFigure :creature="c" :dimmed="!!data.dimmed" :open="!!data.open" />
    <OpenedNode v-if="data.open" class="rounded-b-xl" :node-id="id" kind="creature" :item="c" />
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
import { channelNodeId } from "@/features/graph/model/data/model"
import OpenedNode from "@/features/graph/canvas/opened/OpenedNode.vue"
import CardFigure from "@/features/looks/graph/CardFigure.vue"
import FullBadge from "@/features/graph/team/FullBadge.vue"
import { useModelNames } from "@/features/models/inventory/useModelNames"
import { useI18n } from "@/platform/i18n/i18n"

const nameOfModel = useModelNames()
const props = defineProps({
  id: { type: String, required: true },
  data: { type: Object, required: true },
  selected: { type: Boolean, default: false },
})

const { t } = useI18n()
const openMenu = inject("ktGraphMenu", () => {})
const c = computed(() => props.data.creature)
const statusText = useStatusText()
const status = computed(() => statusStyle(shownStatus(c.value)))

const frameClass = computed(() => {
  if (props.selected) return "border-iolite ring-2 ring-iolite/40 shadow-md"
  if (props.data.lit) return "border-iolite/60"
  if (asksUser(c.value)) return `${ASKS_FRAME} shadow-sm`
  if (c.value.privileged) return "border-iolite/40 shadow-sm"
  return "border-warm-200 dark:border-warm-700 shadow-sm"
})

const rows = computed(() => {
  const ch = (name, cls) => ({ key: `${cls}:${name}`, text: name, cls, title: name, kind: "channel", id: channelNodeId(c.value.sessionId, name) })
  // A privileged node's channel access is total, so listing it would say nothing.
  const channelRows = c.value.privileged
    ? []
    : [
        { key: "listen", label: t("graph.tiers.listens"), chips: c.value.listen.map((n) => ch(n, "kt-graph-chiplet--listen")) },
        { key: "send", label: t("graph.tiers.sends"), chips: c.value.send.map((n) => ch(n, "kt-graph-chiplet--send")) },
      ]
  return [
    ...channelRows,
    {
      key: "wire",
      label: t("graph.tiers.wires"),
      hint: t("graph.legend.wire"),
      chips: props.data.wiresOut.map((w) => ({ key: w.id, text: `→ ${props.data.nameOf(w.target)}`, cls: "kt-graph-chiplet--wire", title: w.prompt || "", kind: "edge", id: w.id })),
    },
  ]
})

function select(chip, event) {
  props.data.onSelect?.(chip.kind, chip.id, event)
}
</script>
