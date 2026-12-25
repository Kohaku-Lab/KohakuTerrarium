<template>
  <div class="kt-graph-creature group relative h-full w-full rounded-lg border bg-white dark:bg-warm-900 overflow-hidden transition-opacity" :class="[frameClass, c.status === 'away' ? 'kt-graph-creature--away' : '', data.dimmed ? 'opacity-25' : '', data.open ? 'is-open' : '']">
    <div class="kt-graph-head relative h-full flex" :title="t('graph.flow.privilegedHint')" :style="data.open ? { flexBasis: `${data.headHeight}px` } : null">
      <Handle id="in" type="target" :position="Position.Top" class="kt-graph-port kt-graph-port--hidden" :connectable="false" />
      <Handle id="out" type="source" :position="Position.Bottom" class="kt-graph-port kt-graph-port--hidden" :connectable="false" />
      <span class="w-1.5 shrink-0" :class="status.bar || status.dot" />
      <div class="flex-1 min-w-0 flex flex-col justify-center px-2.5">
        <div class="flex items-center gap-1.5 min-w-0">
          <span class="i-carbon-security text-xs text-iolite shrink-0" />
          <StatusSign :creature="c" asks-only />
          <span data-words class="kt-graph-text-name font-semibold text-warm-800 dark:text-warm-100 truncate">{{ c.name }}</span>
          <GuestMark v-if="c.guest" data-words class="text-xs" />
          <span class="flex-1" />
          <button class="nodrag kt-graph-more" :title="t('graph.menu.more')" @click.stop="openMenu($event, id)"><span class="i-carbon-overflow-menu-horizontal" /></button>
        </div>
        <div class="kt-graph-text-line truncate">
          <span data-words :class="status.text">{{ statusText(c) }}</span
          ><span data-soft class="text-warm-400"> · {{ nameOfModel(c.model) || c.configName }}</span>
        </div>
      </div>
    </div>
    <CardFigure :creature="c" :dimmed="!!data.dimmed" :open="!!data.open" />
    <OpenedNode v-if="data.open" :node-id="id" kind="creature" :item="c" />
  </div>
</template>

<script setup>
import { computed, inject } from "vue"
import { Handle, Position } from "@vue-flow/core"

import GuestMark from "@/design/marks/GuestMark.vue"
import OpenedNode from "@/features/graph/canvas/opened/OpenedNode.vue"
import StatusSign from "@/features/graph/canvas/nodes/StatusSign.vue"
import { ASKS_FRAME, asksUser, shownStatus, statusStyle } from "@/state/sessions/members/creatureStatus"
import CardFigure from "@/features/looks/graph/CardFigure.vue"
import { useStatusText } from "@/features/graph/useStatusText"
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
  if (props.selected) return "border-iolite ring-2 ring-iolite/40"
  if (props.data.lit) return "border-iolite/60"
  if (asksUser(c.value)) return ASKS_FRAME
  return "border-iolite/40"
})
</script>
