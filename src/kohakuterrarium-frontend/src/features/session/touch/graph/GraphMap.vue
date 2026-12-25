<template>
  <div ref="scroller" class="kt-graph-map kt-v2-canvas overflow-auto overscroll-contain" data-test="graph-map" @wheel="wheelAlong" @click.self="$emit('select', null)">
    <div class="relative mx-auto" :style="{ width: `${width}px` }">
      <div class="kt-v2-canvas sticky top-0 z-2 flex px-[5px] pt-2">
        <button v-for="column in graph.columns" :key="column.id" type="button" class="kt-v2-line kt-v2-panel min-w-0 mx-[3px] h-16 px-0.5 rounded-xl border flex flex-col items-center justify-center gap-1 transition-opacity" :class="[column.dim ? 'opacity-35' : '', column.creature.status === 'away' ? 'border-dashed' : '', selected === column.id ? 'outline outline-2 outline-iolite' : '']" :style="{ width: `${step - 6}px` }" :aria-pressed="selected === column.id" :data-test="`graph-creature-${column.creature.name}`" :data-control="`graph.pick:${column.creature.name}`" @click="toggle(column.id)">
          <span class="h-4 flex items-center gap-1.5">
            <CreatureMark v-if="signOf(column.creature)" :state="signOf(column.creature)" />
            <span v-else-if="column.creature.status === 'busy'" class="i-carbon-circle-dash animate-spin text-aquamarine" />
            <CreatureMark v-else-if="column.creature.status === 'away'" state="away" />
            <span v-else class="w-2 h-2 rounded-full" :class="statusStyle(column.creature.status).dot" />
            <span v-if="column.creature.privileged" class="i-carbon-security text-iolite/80 text-sm" />
            <GuestMark v-if="column.creature.guest" class="text-sm" />
            <span v-if="column.creature.full" class="text-[11px] font-semibold tabular-nums text-amber-shadow dark:text-amber-light" :title="t('graph.team.fullHint', { used: column.creature.below })">{{ column.creature.below }}/{{ column.creature.spawn.limit }}</span>
          </span>
          <span class="max-w-full truncate text-[13.5px] leading-[18px] font-semibold" :class="column.creature.status === 'away' ? 'text-warm-500' : 'text-warm-800 dark:text-warm-100'">{{ column.creature.name }}</span>
        </button>
      </div>
      <div class="relative" :style="{ height: `${height}px` }" @click.self="$emit('select', null)">
        <svg class="absolute inset-0 pointer-events-none" :width="width" :height="height" aria-hidden="true">
          <path v-for="(row, col) in last" v-show="row >= 0" :key="`drop:${col}`" :d="`M${x(col)},0 V${y(row)}`" class="kt-graph-map__drop" :class="graph.columns[col].dim ? 'is-dim' : ''" />
          <g v-for="(row, i) in graph.rows" :key="row.id" :class="[`kt-graph-map__${row.kind}`, row.dim ? 'is-dim' : '']">
            <template v-if="row.kind === 'channel'">
              <path v-if="row.cells.length" :d="`M${x(row.from)},${y(i)} H${x(row.to)}`" />
              <template v-for="cell in row.cells" :key="cell.col">
                <circle :cx="x(cell.col)" :cy="y(i)" r="7" :class="cell.send ? 'is-full' : 'is-open'" />
                <circle v-if="cell.send && cell.listen" :cx="x(cell.col)" :cy="y(i)" r="3" class="is-hole" />
              </template>
            </template>
            <template v-else>
              <g v-for="cell in row.cells" :key="cell.col" :class="cell.dim && !row.dim ? 'is-dim' : ''">
                <path :d="`M${x(row.source)},${y(i)} H${x(cell.col) - side(row, cell) * 11}`" />
                <path class="is-head" :d="`M${x(cell.col) - side(row, cell)},${y(i)} l${-side(row, cell) * 11},-6 v12 z`" />
              </g>
              <circle :cx="x(row.source)" :cy="y(i)" r="4" class="is-full" />
            </template>
          </g>
        </svg>
        <template v-for="(row, i) in graph.rows" :key="row.id">
          <span v-if="row.kind === 'channel' && !row.cells.length" class="absolute left-3 text-[13px] leading-5 text-warm-600 dark:text-warm-400 pointer-events-none" :style="{ top: `${top(i) + 34}px` }">{{ t("touch.graph.noMembers") }}</span>
          <button v-if="row.kind === 'channel'" type="button" class="absolute inset-x-0 flex items-start text-left" :style="{ top: `${top(i)}px`, height: `${ROW}px` }" :aria-pressed="selected === row.id" :data-test="`graph-channel-${row.channel.name}`" @click="toggle(row.id)">
            <span class="sticky left-3 inline-flex items-center h-[22px] mt-1.5 px-2.5 rounded-full font-mono text-[12.5px] font-semibold transition-colors" :class="[row.dim ? 'bg-warm-200 dark:bg-warm-800 text-warm-600 dark:text-warm-400' : 'bg-aquamarine-shadow text-white', selected === row.id ? 'outline outline-2 outline-offset-2 outline-iolite' : '']" :style="{ maxWidth: '240px' }"
              ><span class="truncate"># {{ row.channel.name }}</span></span
            >
          </button>
          <span v-else class="kt-v2-canvas absolute left-3 pr-1.5 text-[13px] leading-5 font-semibold pointer-events-none" :class="[row.kind === 'wire' ? 'text-sapphire dark:text-sapphire-light' : 'text-sage-ink', row.dim ? 'opacity-35' : '']" :style="{ top: `${top(i) + 4}px` }">{{ t(`touch.graph.${row.kind}`) }}</span>
        </template>
      </div>
    </div>
    <p v-if="!graph.rows.length && graph.columns.length > 1" class="sticky left-0 m-0 px-4 py-5 text-sm leading-5 text-warm-600 dark:text-warm-400">{{ t("touch.graph.noLinks") }}</p>
  </div>
</template>

<script setup>
import { useElementSize } from "@vueuse/core"
import { computed, ref } from "vue"

import CreatureMark from "@/design/marks/CreatureMark.vue"
import GuestMark from "@/design/marks/GuestMark.vue"
import { wheelAlong } from "@/design/dom/wheelAlong"
import { statusStyle } from "@/state/sessions/members/creatureStatus"
import { markOf } from "@/state/waiting/asks"
import { lastRows } from "@/features/session/touch/graph/phoneGraph"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The drawing of a phone's graph: creatures on top, a line for every channel
 * with who sends (filled) and who listens (ring), then arrows for direct reach
 * and output wires. `select` gives the tapped creature's or channel's id, or
 * null; more creatures than fit scroll sideways under their own names.
 */
const props = defineProps({
  graph: { type: Object, required: true },
  selected: { type: String, default: null },
  // The names of the creatures that stand still for the user, and of those with a question left open.
  waiting: { type: Array, default: () => [] },
  asked: { type: Array, default: () => [] },
})
const emit = defineEmits(["select"])

const ROW = 74
const LINK = 58
const LINE = { channel: 46, link: 38 }
const MIN_STEP = 86

const { t } = useI18n()
const scroller = ref(null)
const { width: room } = useElementSize(scroller)

const count = computed(() => props.graph.columns.length || 1)
const step = computed(() => Math.max(MIN_STEP, Math.min(180, ((room.value || 360) - 10) / count.value)))
const width = computed(() => step.value * count.value + 10)
const last = computed(() => lastRows(props.graph))
const tops = computed(() => {
  let at = 8
  return props.graph.rows.map((row) => {
    const top = at
    at += row.kind === "channel" ? ROW : LINK
    return top
  })
})
const height = computed(() => (tops.value.length ? tops.value[tops.value.length - 1] + ROW + 16 : 0))

/** The question mark of `creature`, or "" for one that has none now. */
function signOf({ name, status }) {
  const mark = markOf(status, { waits: props.waiting.includes(name), asked: props.asked.includes(name) })
  return mark === status ? "" : mark
}
const x = (col) => 5 + step.value * (col + 0.5)
const top = (i) => tops.value[i]
const y = (i) => (i < 0 ? 0 : top(i) + (props.graph.rows[i].kind === "channel" ? LINE.channel : LINE.link))
const side = (row, cell) => (cell.col > row.source ? 1 : -1)
const toggle = (id) => emit("select", props.selected === id ? null : id)
</script>

<style scoped>
.kt-graph-map path,
.kt-graph-map circle {
  fill: none;
  transition: opacity 0.15s;
}
.kt-graph-map .is-dim {
  opacity: 0.15;
}
.kt-graph-map__drop {
  stroke: var(--kt-color-warm-300);
  stroke-width: 1.6;
}
.dark .kt-graph-map__drop {
  stroke: var(--kt-color-warm-600);
}
.kt-graph-map__channel {
  stroke: var(--kt-color-aquamarine);
  stroke-width: 3;
}
.kt-graph-map__direct {
  stroke: var(--kt-color-sage);
  stroke-width: 2;
  stroke-dasharray: 6 4;
}
.kt-graph-map__wire {
  stroke: var(--kg-mark-sapphire);
  stroke-width: 2;
}
.kt-graph-map__channel .is-full {
  fill: var(--kt-color-aquamarine);
}
.kt-graph-map__channel .is-open {
  fill: var(--kt-graph-map-ground);
}
.kt-graph-map__channel .is-hole {
  fill: var(--kt-graph-map-ground);
  stroke: none;
}
.kt-graph-map__direct :is(.is-head, .is-full) {
  fill: var(--kt-color-sage);
  stroke: none;
}
.kt-graph-map__wire :is(.is-head, .is-full) {
  fill: var(--kg-mark-sapphire);
  stroke: none;
}
.kt-graph-map {
  --kt-graph-map-ground: #fff;
}
.dark .kt-graph-map {
  --kt-graph-map-ground: var(--kt-color-warm-900);
}
</style>
