<template>
  <div ref="rootEl" class="relative h-full w-full">
    <div ref="scrollEl" class="kt-bus h-full w-full overflow-auto" tabindex="0" role="toolbar" :aria-label="t('graph.view.bus')" :aria-roledescription="t('keys.graph')" @keydown="onKeydown" @contextmenu.self.prevent>
      <div v-if="!bus.columns.length" class="h-full flex items-center justify-center kt-text-body text-warm-500">{{ t("graph.empty.title") }}</div>
      <div v-else class="kt-bus-grid relative" :style="{ width: `${HEAD + across + 24}px` }">
        <div v-if="bus.bands.length" class="kt-bus-sticky-top flex" :style="{ paddingLeft: `${HEAD}px` }">
          <div v-for="(band, i) in bus.bands" :key="band.id" class="kt-bus-band-head" :style="bandStyle(band, i)">
            <span :class="[groupIcon(band.kind), band.kind === 'control' ? 'text-iolite' : '']" />
            <span class="truncate">{{ band.group ? groupTitle(band.group, t) : band.label }}</span>
          </div>
        </div>

        <div class="kt-bus-sticky-top kt-bus-colheads flex" :style="{ top: bus.bands.length ? '28px' : '0' }">
          <div class="kt-bus-corner shrink-0" :style="{ width: `${HEAD}px` }">
            <span class="kt-text-micro text-warm-500">{{ t("graph.bus.creatures") }}</span>
          </div>
          <div v-for="(col, i) in bus.columns" :key="col.id" class="kt-bus-col" :class="opened[col.id] ? 'is-open' : ''" :style="{ width: `${widths[i]}px` }">
            <div class="kt-bus-colcard group" :class="[isSelected(col.id) ? 'kt-bus-colcard--selected' : asksUser(col.creature) ? 'kt-bus-colcard--asks' : '', col.creature.status === 'away' ? 'kt-graph-creature--away' : '', dim(col.id)]" :style="opened[col.id] ? { height: `${opened[col.id].height}px` } : null" :data-node="col.id" role="group" :aria-label="col.creature.name">
              <div class="kt-graph-head relative" @click="toggle($event, 'creature', col.id)" @contextmenu.prevent="menu($event, { kind: 'creature', item: col.creature }, col.id)">
                <RowButton :aria-expanded="!!opened[col.id]" :aria-label="`${col.creature.name}, ${statusText(col.creature)}`" @keydown.enter.space.stop.prevent="byKey('creature', col.id)" @keyup.space.prevent />
                <div class="flex items-center gap-1 min-w-0">
                  <StatusSign :creature="col.creature" />
                  <span class="kt-bus-colname kt-text-caption font-semibold min-w-0 line-clamp-2" :title="col.creature.name">{{ col.creature.name }}</span>
                  <span v-if="col.creature.privileged" class="i-carbon-security kt-text-micro text-iolite shrink-0" :title="t('graph.node.privileged')" />
                  <GuestMark v-if="col.creature.guest" class="kt-text-micro" />
                  <span class="flex-1" />
                  <button class="kt-tap-around kt-graph-more" :title="t('graph.menu.more')" :aria-label="`${t('graph.menu.more')}: ${col.creature.name}`" @click.stop="menu($event, { kind: 'creature', item: col.creature }, col.id)"><span class="i-carbon-overflow-menu-horizontal" /></button>
                </div>
                <div v-if="col.creature.status === 'away'" class="kt-text-micro text-warm-500 truncate" :title="statusText(col.creature)">{{ statusText(col.creature) }}</div>
                <div v-else-if="asksUser(col.creature)" class="kt-text-micro truncate" :class="statusStyle('asks').text">{{ statusText(col.creature) }}</div>
                <FullBadge v-else-if="col.creature.full" :creature="col.creature" />
                <div v-else class="kt-text-micro text-warm-500 truncate font-mono">{{ nameOfModel(col.creature.model) || col.creature.configName }}</div>
              </div>
              <OpenedNode v-if="opened[col.id]" :node-id="col.id" kind="creature" :item="col.creature" />
            </div>
          </div>
        </div>

        <div class="kt-bus-section" :style="{ width: `${HEAD}px` }">{{ t("graph.bus.channels") }}</div>
        <template v-for="row in bus.channelRows" :key="row.id">
          <div class="kt-bus-row relative flex" :class="[isSelected(row.id) ? 'kt-bus-row--selected' : '', dim(row.id)]">
            <div class="kt-bus-rowhead shrink-0" :style="{ width: `${HEAD}px` }">
              <div class="kt-graph-channel kt-graph-head group relative h-7 rounded-full flex items-center gap-1.5 pl-2.5 pr-1 cursor-pointer min-w-0" :class="isSelected(row.id) ? 'kt-graph-channel--selected' : ''" :data-node="row.id" @click="toggle($event, 'channel', row.id)" @contextmenu.prevent="menu($event, { kind: 'channel', item: row.channel }, row.id)">
                <RowButton :aria-expanded="!!opened[row.id]" :aria-label="row.channel.name" @keydown.enter.space.stop.prevent="byKey('channel', row.id)" @keyup.space.prevent />
                <span class="i-carbon-flow-stream kt-text-body shrink-0" />
                <span class="font-mono kt-text-caption font-semibold truncate">{{ row.channel.name }}</span>
                <span class="flex-1" />
                <button class="kt-tap-around kt-graph-more kt-graph-more--on-fill" :title="t('graph.menu.more')" :aria-label="`${t('graph.menu.more')}: ${row.channel.name}`" @click.stop="menu($event, { kind: 'channel', item: row.channel }, row.id)"><span class="i-carbon-overflow-menu-horizontal" /></button>
              </div>
            </div>
            <div v-if="row.span" class="kt-bus-rail kt-bus-rail--channel" :class="pulsing(row.id) ? 'kt-bus-rail-pulse' : ''" :style="railStyle(row.span)" />
            <button v-for="(col, i) in bus.columns" :key="col.id" class="kt-bus-cell shrink-0" :class="col.control ? 'kt-bus-cell--control' : ''" :style="{ width: `${widths[i]}px` }" :title="cellTitle(row, col)" :disabled="view.isSample" @click="cycle(row, col)" @contextmenu.prevent="cellMenu($event, row, col)">
              <span class="kt-bus-tap" :class="`kt-bus-tap--${row.cells.get(col.id)?.mode || 'none'}`" />
            </button>
          </div>
          <div v-if="opened[row.id]" class="kt-bus-room" :data-room="row.id" role="group" :aria-label="t('said.channel', { name: row.channel.name })">
            <div class="kt-graph-channel is-open" :style="{ width: `${opened[row.id].width}px`, height: `${opened[row.id].height}px` }">
              <OpenedNode class="kt-graph-channel-body" :node-id="row.id" kind="channel" :item="row.channel" />
            </div>
          </div>
        </template>

        <template v-if="bus.wireRows.length">
          <div class="kt-bus-section kt-bus-section--wire" :title="t('graph.legend.wire')" :style="{ width: `${HEAD}px` }">{{ t("graph.bus.wires") }}</div>
          <div v-for="row in bus.wireRows" :key="row.id" class="kt-bus-row relative flex" :class="[isSelected(row.id) ? 'kt-bus-row--selected' : '', dim(row.id)]" :title="wireTitle(row)">
            <div class="kt-bus-rowhead shrink-0" :style="{ width: `${HEAD}px` }">
              <div class="kt-bus-wirechip group" :class="isSelected(row.id) ? 'kt-bus-wirechip--selected' : ''" role="button" tabindex="0" @click="openLine($event, row.id)" @keydown.enter.space.self.stop.prevent="lineByKey($event, row.id)" @contextmenu.prevent="menu($event, { kind: 'edge', item: row.edge }, row.id)">
                <span class="kt-bus-diamond shrink-0" />
                <span class="truncate">{{ nameAt(row.from) }} → {{ nameAt(row.to) }}</span>
                <span v-if="row.edge.withContent === false" class="kt-text-micro opacity-70 shrink-0">{{ t("graph.edge.ping") }}</span>
              </div>
            </div>
            <div class="kt-bus-rail kt-bus-rail--wire" :class="row.edge.withContent === false ? 'kt-bus-rail--ping' : ''" :style="railStyle(row.span)" />
            <div v-for="(col, i) in bus.columns" :key="col.id" class="kt-bus-cell shrink-0" :style="{ width: `${widths[i]}px` }">
              <span v-if="i === row.from" class="kt-bus-diamond kt-bus-diamond--source" />
              <span v-else-if="i === row.to" class="kt-bus-arrowhead" :class="row.to < row.from ? 'kt-bus-arrowhead--left' : ''" />
            </div>
          </div>
        </template>
      </div>
    </div>
    <PlaceCard v-if="card && (subject || card.request)" :view="view" :actions="actions" :at="card.at" :subject="subject" :request="card.request" @ask="ask" @close="closeCard" @went="(id) => goTo(id)" />
  </div>
</template>

<script setup>
import { computed, nextTick, ref } from "vue"

import GuestMark from "@/design/marks/GuestMark.vue"
import RowButton from "@/design/RowButton.vue"
import { useMachineTexts } from "@/state/machines/useMachineTexts"
import OpenedNode from "@/features/graph/canvas/opened/OpenedNode.vue"
import PlaceCard from "@/features/graph/canvas/opened/PlaceCard.vue"
import { usePlaceCard } from "@/features/graph/canvas/opened/usePlaceCard"
import StatusSign from "@/features/graph/canvas/nodes/StatusSign.vue"
import { groupIcon, groupTitle } from "@/features/graph/graphTheme"
import { asksUser, statusStyle } from "@/state/sessions/members/creatureStatus"
import FullBadge from "@/features/graph/team/FullBadge.vue"
import { useStatusText } from "@/features/graph/useStatusText"
import { useGraphLiveStore } from "@/features/graph/store/live"
import { useModelNames } from "@/features/models/inventory/useModelNames"
import { busModel, nextMembership } from "@/features/graph/model/layout/place/bus"
import { lineWords } from "@/features/graph/model/line"
import { buttonMenuAnchor, contextMenuAnchor } from "@/design/menu/useFloatingMenu"
import { useI18n } from "@/platform/i18n/i18n"
import { ownPx } from "@/platform/device/pageZoom"
import { enterPage } from "@/platform/keyboard/focus/regions"

const nameOfModel = useModelNames()
const props = defineProps({
  view: { type: Object, required: true },
  actions: { type: Object, required: true },
})
const emit = defineEmits(["request-delete", "menu"])

const HEAD = 224
const COL = 128
const COL_PAD = 8
const HEADS = 92
const EDGE = 12

const { t } = useI18n()
const statusText = useStatusText()
const { changeWaits } = useMachineTexts()
const live = useGraphLiveStore()
const bus = computed(() => busModel(props.view.projection))

const rootEl = ref(null)
const scrollEl = ref(null)
const opened = computed(() => props.view.opened || {})

// The column of an opened creature is as wide as its chat.
const widths = computed(() => bus.value.columns.map((col) => (opened.value[col.id] ? opened.value[col.id].width + COL_PAD : COL)))
const across = computed(() => startOf(bus.value.columns.length))
const startOf = (index) => widths.value.slice(0, index).reduce((sum, width) => sum + width, 0)

function isSelected(id) {
  return props.view.selection?.id === id
}

function dim(id) {
  return props.view.projection.dimmed.has(id) ? "opacity-25" : ""
}

function select(kind, id) {
  props.view.select(kind, id)
}

// ── opening in place ────────────────────────────────────────────────

function toggle(event, kind, id) {
  select(kind, id)
  // The second click of a double click does not close what the first one opened.
  if (event.detail > 1) return
  if (opened.value[id]) props.view.closeNode(id)
  else openNode(id)
}

/** Enter on a head: open it and go in, or go into what is open. */
async function byKey(kind, id) {
  select(kind, id)
  if (!opened.value[id]) openNode(id)
  await nextTick()
  const parts = [...scrollEl.value.querySelectorAll(".kt-graph-opened")]
  const own = parts.find((el) => el.closest("[data-node], [data-room]").matches(`[data-node="${CSS.escape(id)}"], [data-room="${CSS.escape(id)}"]`))
  if (own) enterPage(own)
}

function lineByKey(event, id) {
  const { left, bottom } = event.currentTarget.getBoundingClientRect()
  openLine({ clientX: left, clientY: bottom }, id)
}

const kindOf = (id) => (bus.value.columns.some((c) => c.id === id) ? "creature" : bus.value.channelRows.some((r) => r.id === id) ? "channel" : null)

/** Open a creature or channel below its head, on the tab `tab`; false for anything else. */
function openNode(id = props.view.selection?.id, tab = "chat") {
  const kind = kindOf(id)
  if (!kind) return false
  const { clientWidth, clientHeight } = scrollEl.value
  props.view.openNode(id, kind, tab, { width: clientWidth - 2 * EDGE, height: clientHeight - HEADS })
  void reveal(id)
  return true
}

/** Scroll the head of `id`, and what is open below it, into view beside the fixed heads. */
async function reveal(id) {
  await nextTick()
  const box = scrollEl.value
  const column = bus.value.columns.findIndex((c) => c.id === id)
  if (column >= 0) {
    const [left, width] = [HEAD + startOf(column), widths.value[column]]
    const most = left + width - box.clientWidth + EDGE
    box.scrollLeft = Math.max(most, Math.min(box.scrollLeft, left - Math.min(HEAD, Math.max(0, box.clientWidth - width))))
    return
  }
  const row = box.querySelector(`[data-node="${CSS.escape(id)}"]`)
  if (!row) return
  const top = row.getBoundingClientRect().top - box.getBoundingClientRect().top + box.scrollTop
  const height = 40 + (opened.value[id]?.height || 0)
  box.scrollTop = Math.min(top - HEADS, Math.max(box.scrollTop, top + height - box.clientHeight + EDGE))
}

const { card, subject, show, close: closeCard, ask } = usePlaceCard(props.view)

/** The card of a line, group or question at a point of the window, else in the middle. */
function showCard(at, { id = null, request = null } = {}) {
  const { left, top, width, height } = rootEl.value.getBoundingClientRect()
  const [x, y] = at ? [at.x - left, at.y - top] : [width / 2, height / 3]
  show({ x: ownPx(x), y: ownPx(y) }, { id, request })
}

function openLine(event, id) {
  select("edge", id)
  showCard({ x: event.clientX, y: event.clientY }, { id })
}

function goTo(id, at = null) {
  if (kindOf(id)) void reveal(id)
  else showCard(at, { id })
}

function wireTitle(row) {
  const nameOf = (id) => props.view.index?.get(id)?.item?.name || id
  return lineWords(row.edge, { nameOf, itemOf: () => null, t }).join("\n")
}

function bandStyle(band, i) {
  const start = startOf(band.start)
  return { width: `${startOf(band.start + band.span) - start}px`, marginLeft: i ? 0 : `${start}px` }
}

function menu(event, target, id) {
  props.view.select(target.kind, id)
  const anchor = event.type === "click" ? buttonMenuAnchor(event) : contextMenuAnchor(event)
  emit("menu", { ...anchor, target })
}

function nameAt(index) {
  return bus.value.columns[index]?.creature.name || "?"
}

function railStyle(span) {
  const middle = (index) => startOf(index) + widths.value[index] / 2
  return { left: `${HEAD + middle(span[0])}px`, width: `${middle(span[1]) - middle(span[0])}px` }
}

function pulsing(id) {
  const at = live.pulses[id]
  return at && Date.now() - at < 900
}

const sessionName = (id) => props.view.model.sessions.find((s) => s.id === id)?.name || id

function cellTitle(row, col) {
  const mode = row.cells.get(col.id)?.mode || "none"
  const now = mode === "none" ? t("graph.bus.notMember") : t(`graph.edge.mode.${mode}`)
  const next = isForeign(row, col) ? t("graph.join.sessions", { a: sessionName(row.channel.sessionId), b: sessionName(col.creature.sessionId) }) : t("graph.bus.clickToCycle")
  return `${col.creature.name} · ${row.channel.name}: ${now}\n${changeWaits(col.creature) || next}`
}

const isForeign = (row, col) => row.channel.sessionId !== col.creature.sessionId

function cycle(row, col) {
  // A creature of another session listens first, which makes the two sessions one.
  if (isForeign(row, col)) return props.actions.connect("listen", { kind: "channel", channel: row.channel }, { kind: "creature", creature: col.creature })
  const from = row.cells.get(col.id)?.mode || "none"
  props.actions.setMembership(col.creature, row.channel.name, from, nextMembership(from))
}

function cellMenu(event, row, col) {
  const cell = row.cells.get(col.id)
  if (!cell) return menu(event, { kind: "creature", item: col.creature }, col.id)
  const edge = props.view.index.get(cell.edgeId)?.item
  if (edge) menu(event, { kind: "edge", item: edge }, cell.edgeId)
}

function onKeydown(e) {
  if (e.target?.closest?.(".kt-graph-opened")) return
  if (e.key === "Escape") {
    if (props.view.selection) e.preventDefault()
    props.view.select(null)
  }
  if ((e.key === "Delete" || e.key === "Backspace") && props.view.selection) emit("request-delete")
  if (e.key === "Enter" && e.target === scrollEl.value && props.view.selection && !openNode()) showCard(null, { id: props.view.selection.id })
}

/** Back to the first column and row; false when they are in view. */
function fit() {
  const { scrollLeft, scrollTop } = scrollEl.value
  scrollEl.value.scrollTo(0, 0)
  return scrollLeft + scrollTop > 0
}

defineExpose({ fit, rearrange: async () => false, openNode, showCard, goTo })
</script>
