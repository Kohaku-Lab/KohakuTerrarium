<template>
  <section class="kt-graph-opened nodrag nopan nowheel" role="document" tabindex="-1" :aria-label="item.name" data-test="graph-opened" @keydown.esc="leave" @click.stop @dblclick.stop @contextmenu.stop>
    <div class="flex items-center gap-1 h-9 [@media(pointer:coarse)]:h-11 px-2 border-y border-warm-200 dark:border-warm-700 shrink-0" role="tablist" :aria-label="item.name">
      <button v-for="entry in TABS" :key="entry.id" role="tab" class="px-2.5 h-7 rounded kt-text-caption flex items-center gap-1.5" :class="tab === entry.id ? 'bg-iolite/12 text-iolite-shadow dark:text-iolite-light font-medium' : 'text-warm-500 hover:text-warm-800 dark:hover:text-warm-200'" :aria-selected="tab === entry.id" :data-test="`graph-opened-${entry.id}`" @click="show(entry.id)"><span :class="entry.icon" />{{ t(`graph.dock.${entry.id}`) }}</button>
      <span class="flex-1" />
      <TextSizeButton class="w-7 h-7 rounded text-warm-400 hover:text-warm-700 dark:hover:text-warm-200" :place="PLACES[tab]" />
      <button class="w-7 h-7 rounded shrink-0 inline-flex items-center justify-center text-warm-400 hover:text-warm-700 dark:hover:text-warm-200" :title="t('graph.dock.close')" data-test="graph-opened-close" @click="close"><span class="i-carbon-close" /></button>
    </div>
    <div v-if="chatShown" v-show="tab === 'chat'" class="flex-1 min-h-0 flex flex-col"><component :is="nodeConversation" class="flex-1 min-h-0" :session-id="item.sessionId" :creature="kind === 'creature' ? item : null" :channel="kind === 'channel' ? item : null" :sample="view.isSample" :box="view.opened[nodeId]" /></div>
    <div v-if="tab === 'details'" v-text-place="PLACES.details" class="flex-1 min-h-0 overflow-y-auto p-3" :style="textZoom(PLACES.details)" @click.capture="before = view.selection" @click="onDetails">
      <ConfirmCard v-if="request" :key="request.title" class="mb-3" :request="request" @cancel="ask(null)" @done="ask(null)" />
      <CreatureDetails v-if="kind === 'creature'" :view="view" :actions="actions" :creature="item" @open-chat="show('chat')" @confirm="ask" />
      <ChannelDetails v-else :view="view" :actions="actions" :channel="item" @open-chat="show('chat')" @confirm="ask" />
      <GraphSlots variant="panel" :kind="kind" :item="item" />
    </div>
    <!-- A browser moves a touch to what listens for clicks nearby; with a listener the grip keeps its own. -->
    <span class="kt-graph-size" :aria-label="t('grip.size', { name: item.name })" :aria-description="t('grip.hint')" v-bind="corner" data-test="graph-node-size" @click.stop @pointerdown.stop="startSizing" />
  </section>
</template>

<script setup>
import { computed, inject, ref, watch } from "vue"

import { holdPointer } from "@/design/dom/holdPointer"
import { cornerGrip } from "@/design/split/gripKeys"
import TextSizeButton from "@/design/textSize/TextSizeButton.vue"
import GraphSlots from "@/ext/kinds/graph/GraphSlots.vue"
import { toCanvas } from "@/features/graph/canvas/opened/toCanvas"
import { nodeConversation } from "@/features/graph/canvas/opened/nodeConversation"
import ChannelDetails from "@/features/graph/details/ChannelDetails.vue"
import ConfirmCard from "@/features/graph/details/ConfirmCard.vue"
import CreatureDetails from "@/features/graph/details/CreatureDetails.vue"
import { OPEN_MIN, OPEN_SIZE } from "@/features/graph/store/view"
import { useI18n } from "@/platform/i18n/i18n"
import { textZoom } from "@/platform/textSize/sizes"
import { vTextPlace } from "@/platform/textSize/textPlace"

/** What an opened node holds below its head: its conversation, and its details as a second tab. */
const props = defineProps({
  nodeId: { type: String, required: true },
  kind: { type: String, required: true },
  item: { type: Object, required: true },
})

const TABS = [
  { id: "chat", icon: "i-carbon-chat" },
  { id: "details", icon: "i-carbon-information" },
]

/** The places whose text sizes the tabs have (`platform/textSize/places.js`). */
const PLACES = { chat: "graphChat", details: "graphDetails" }

const { t } = useI18n()
const { view, actions, asked, goTo } = inject("ktGraphParts")

const tab = computed(() => view.opened[props.nodeId]?.tab || "chat")
const request = computed(() => (asked.value?.id === props.nodeId ? asked.value.request : null))
const chatShown = ref(false)
watch(tab, (now) => (chatShown.value ||= now === "chat"), { immediate: true })

function close(event) {
  toCanvas(event.target)
  view.closeNode(props.nodeId)
}

/** Esc goes back to the head of the node, unless something in here had a use for it. */
function leave(event) {
  const from = event.currentTarget
  setTimeout(() => event.defaultPrevented || toCanvas(from))
}

const show = (id) => view.openNode(props.nodeId, props.kind, id)
const ask = (next) => (asked.value = next && { id: props.nodeId, request: next })

// A name in the details selects its node or line.
let before = null
function onDetails(event) {
  const now = view.selection
  if (now && now !== before && now.id !== props.nodeId) goTo(now.id, { x: event.clientX, y: event.clientY })
}

// Twice the usual size is the most that End gives; the pointer goes further.
const corner = computed(() => {
  const usual = OPEN_SIZE[props.kind]
  const set = (size) => view.sizeNode(props.nodeId, size)
  return cornerGrip({ now: { ...usual, ...view.opened[props.nodeId] }, min: OPEN_MIN, max: { width: usual.width * 2, height: usual.height * 2 }, set, reset: () => set(usual) })
})

function startSizing(event) {
  const node = event.target.closest(".kt-graph-opened").parentElement
  const card = node.getBoundingClientRect()
  const zoom = card.width / node.offsetWidth
  const from = { x: event.clientX, y: event.clientY }
  holdPointer(event, {
    move: (e) => view.sizeNode(props.nodeId, { width: (card.width + e.clientX - from.x) / zoom, height: (card.height + e.clientY - from.y) / zoom }),
  })
}
</script>
