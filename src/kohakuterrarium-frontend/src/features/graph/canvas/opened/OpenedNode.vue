<template>
  <section class="kt-graph-opened nodrag nopan nowheel" data-test="graph-opened" @click.stop @dblclick.stop @contextmenu.stop>
    <div class="flex items-center gap-1 h-9 px-2 border-y border-warm-200 dark:border-warm-700 shrink-0" role="tablist">
      <button v-for="entry in TABS" :key="entry.id" role="tab" class="px-2.5 h-7 rounded text-xs flex items-center gap-1.5" :class="tab === entry.id ? 'bg-iolite/12 text-iolite-shadow dark:text-iolite-light font-medium' : 'text-warm-500 hover:text-warm-800 dark:hover:text-warm-200'" :aria-selected="tab === entry.id" :data-test="`graph-opened-${entry.id}`" @click="show(entry.id)"><span :class="entry.icon" />{{ t(`graph.dock.${entry.id}`) }}</button>
      <span class="flex-1" />
      <template v-if="tab === 'chat'">
        <button v-for="by in [-1, 1]" :key="by" class="kt-graph-text-size" :title="t(by < 0 ? 'graph.chat.smaller' : 'graph.chat.larger')" :disabled="!canStep(by)" :data-test="`graph-chat-${by < 0 ? 'smaller' : 'larger'}`" @click="stepSize(by)"><span :class="by < 0 ? 'text-[10px]' : 'text-[14px]'" aria-hidden="true">A</span></button>
      </template>
      <button class="i-carbon-close text-warm-400 hover:text-warm-700 dark:hover:text-warm-200" :title="t('graph.dock.close')" data-test="graph-opened-close" @click="view.closeNode(nodeId)" />
    </div>
    <NodeChat v-if="chatShown" v-show="tab === 'chat'" class="flex-1 min-h-0" :session-id="item.sessionId" :creature="kind === 'creature' ? item : null" :channel="kind === 'channel' ? item : null" :sample="view.isSample" :style="{ zoom: size }" />
    <div v-if="tab === 'details'" class="flex-1 min-h-0 overflow-y-auto p-3" @click.capture="before = view.selection" @click="onDetails">
      <ConfirmCard v-if="request" :key="request.title" class="mb-3" :request="request" @cancel="ask(null)" @done="ask(null)" />
      <CreatureDetails v-if="kind === 'creature'" :view="view" :actions="actions" :creature="item" @open-chat="show('chat')" @confirm="ask" />
      <ChannelDetails v-else :view="view" :actions="actions" :channel="item" @open-chat="show('chat')" @confirm="ask" />
      <GraphSlots variant="panel" :kind="kind" :item="item" />
    </div>
    <span class="kt-graph-size" data-test="graph-node-size" @pointerdown.stop="startSizing" />
  </section>
</template>

<script setup>
import { computed, inject, ref, watch } from "vue"

import { holdPointer } from "@/design/dom/holdPointer"
import GraphSlots from "@/ext/kinds/GraphSlots.vue"
import NodeChat from "@/features/graph/canvas/opened/NodeChat.vue"
import ChannelDetails from "@/features/graph/details/ChannelDetails.vue"
import ConfirmCard from "@/features/graph/details/ConfirmCard.vue"
import CreatureDetails from "@/features/graph/details/CreatureDetails.vue"
import { useI18n } from "@/platform/i18n/i18n"
import { useGraphChatSize } from "@/platform/theme/graphChatSize"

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

const { t } = useI18n()
const { size, stepSize, canStep } = useGraphChatSize()
const { view, actions, asked, goTo } = inject("ktGraphParts")

const tab = computed(() => view.opened[props.nodeId]?.tab || "chat")
const request = computed(() => (asked.value?.id === props.nodeId ? asked.value.request : null))
const chatShown = ref(false)
watch(tab, (now) => (chatShown.value ||= now === "chat"), { immediate: true })

const show = (id) => view.openNode(props.nodeId, props.kind, id)
const ask = (next) => (asked.value = next && { id: props.nodeId, request: next })

// A name in the details selects its node or line.
let before = null
function onDetails(event) {
  const now = view.selection
  if (now && now !== before && now.id !== props.nodeId) goTo(now.id, { x: event.clientX, y: event.clientY })
}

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
