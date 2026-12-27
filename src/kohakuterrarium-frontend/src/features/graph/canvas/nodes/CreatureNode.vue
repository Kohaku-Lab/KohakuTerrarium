<template>
  <div class="kt-graph-creature group relative h-full w-full rounded-xl border bg-white dark:bg-warm-900 transition-[opacity,box-shadow] duration-150" :class="[frameClass, c.status === 'away' ? 'kt-graph-creature--away' : '', data.dimmed ? 'opacity-25' : '', data.open ? 'is-open' : '']" :data-control="`graph.node:${c.name}`">
    <NodePorts :node-id="id" kind="creature" :name="c.name" :direction="data.direction" :lit="data.litPort" />

    <CardFigure :creature="c" :dimmed="!!data.dimmed" :open="!!data.open" />
    <div v-if="lod === 'far'" class="kt-graph-head h-full flex items-center gap-2 px-3 min-w-0">
      <StatusSign :creature="c" large />
      <span data-words class="text-2xl font-semibold text-warm-800 dark:text-warm-100 truncate">{{ c.name }}</span>
      <span v-if="c.full" class="i-carbon-group text-2xl text-amber shrink-0 ml-auto" :title="t('graph.team.fullHint', { used: c.below })" />
    </div>
    <div v-else class="kt-graph-head h-full flex flex-col justify-center gap-1 pl-3 pr-4 min-w-0">
      <div class="flex items-center gap-1.5 min-w-0">
        <StatusSign :creature="c" />
        <span data-words class="kt-graph-text-name font-semibold text-warm-800 dark:text-warm-100 truncate">{{ c.name }}</span>
        <span v-if="c.privileged" data-words class="i-carbon-security text-xs text-iolite shrink-0" :title="t('graph.node.privileged')" />
        <GuestMark v-if="c.guest" data-words class="text-xs" />
        <span class="flex-1" />
        <GraphSlots variant="badge" kind="creature" :item="c" />
        <SiteChip v-if="c.workNode || data.showHost" data-soft class="!shrink min-w-0 max-w-[45%]" :node-id="c.workNode || c.hostId" />
        <button class="nodrag kt-tap-around kt-graph-more" :title="t('graph.menu.more')" @click.stop="openMenu($event, id)"><span class="i-carbon-overflow-menu-horizontal" /></button>
      </div>
      <div class="flex items-center gap-1.5 min-w-0 kt-graph-text-line">
        <span data-words class="whitespace-nowrap" :class="[status.text, c.status === 'away' ? 'truncate shrink-0 max-w-[75%]' : 'shrink-0']">{{ statusLabel }}</span>
        <span data-soft class="flex items-center gap-1.5 min-w-0">
          <span class="text-warm-300 dark:text-warm-600">·</span>
          <span class="font-mono text-warm-500 truncate">{{ c.guest ? t("guests.mark") : nameOfModel(c.model) || c.configName || "—" }}</span>
        </span>
        <FullBadge :creature="c" data-words class="ml-auto" />
      </div>
      <div v-if="lod === 'near'" class="flex items-center gap-1 min-w-0 kt-graph-text-line font-mono">
        <span v-if="c.subagents.length" data-soft class="min-w-0 truncate px-1 rounded bg-taaffeite/12 text-taaffeite-shadow dark:text-taaffeite-light" :title="c.subagents.join(', ')"><span class="kt-node-sign">◇</span> {{ t("graph.node.subagentCount", { count: c.subagents.length }) }}</span>
        <span v-if="c.status !== 'away'" data-soft class="shrink-0 whitespace-nowrap px-1 rounded bg-warm-100 dark:bg-warm-800 text-warm-500" :title="t('graph.node.tools')">{{ t("graph.node.toolCount", { count: c.tools }) }}</span>
      </div>
    </div>
    <OpenedNode v-if="data.open" class="rounded-b-xl" :node-id="id" kind="creature" :item="c" />
  </div>
</template>

<script setup>
import { computed, inject } from "vue"

import GuestMark from "@/design/marks/GuestMark.vue"
import { useOwnFlow } from "@/design/dom/ownFlow"
import SiteChip from "@/features/cluster/SiteChip.vue"
import StatusSign from "@/features/graph/canvas/nodes/StatusSign.vue"
import NodePorts from "@/features/graph/canvas/ports/NodePorts.vue"
import OpenedNode from "@/features/graph/canvas/opened/OpenedNode.vue"
import CardFigure from "@/features/looks/graph/CardFigure.vue"
import { lodForZoom } from "@/features/graph/graphTheme"
import { ASKS_FRAME, asksUser, shownStatus, statusStyle } from "@/state/sessions/members/creatureStatus"
import { useStatusText } from "@/features/graph/useStatusText"
import FullBadge from "@/features/graph/team/FullBadge.vue"
import GraphSlots from "@/ext/kinds/graph/GraphSlots.vue"
import { useModelNames } from "@/features/models/inventory/useModelNames"
import { useI18n } from "@/platform/i18n/i18n"

const nameOfModel = useModelNames()
const props = defineProps({
  id: { type: String, required: true },
  data: { type: Object, required: true },
  selected: { type: Boolean, default: false },
})

const { t } = useI18n()
const { viewport } = useOwnFlow()
const openMenu = inject("ktGraphMenu", () => {})

const c = computed(() => props.data.creature)
const lod = computed(() => lodForZoom(viewport.value.zoom))
const status = computed(() => statusStyle(shownStatus(c.value)))
const statusText = useStatusText()
const statusLabel = computed(() => statusText(c.value))

const frameClass = computed(() => {
  if (props.selected) return "border-iolite ring-2 ring-iolite/40 shadow-md"
  if (props.data.lit) return "border-iolite/60 shadow-md"
  if (asksUser(c.value)) return `${ASKS_FRAME} shadow-sm`
  if (c.value.privileged) return "border-iolite/40 shadow-sm"
  return "border-warm-200 dark:border-warm-700 shadow-sm"
})
</script>

<style>
/* A font for Chinese draws the sign as wide as one of its letters. */
:root:lang(zh-TW) .kt-node-sign {
  font-size: 0.6em;
  vertical-align: 0.15em;
}
</style>
