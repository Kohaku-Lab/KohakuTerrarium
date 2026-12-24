<template>
  <section ref="el" class="kt-graph-card nowheel" :class="subject ? '' : 'kt-graph-card--ask'" :style="place" data-test="graph-place-card" @click="onClick" @keydown.esc.stop="$emit('close')" @contextmenu.stop>
    <button v-if="subject" class="kt-graph-card-close i-carbon-close text-warm-400 hover:text-warm-700 dark:hover:text-warm-200" :title="t('graph.line.close')" data-test="graph-place-card-close" @click="$emit('close')" />
    <ConfirmCard v-if="request" :key="request.title" :class="subject ? 'mb-3 mt-5' : ''" :request="request" @cancel="$emit('ask', null)" @done="$emit('ask', null)" />
    <EdgeDetails v-if="subject?.kind === 'edge'" :view="view" :actions="actions" :edge="subject.item" />
    <template v-else-if="subject?.kind === 'channel'">
      <ChannelDetails :view="view" :actions="actions" :channel="subject.item" :opens-chat="false" @confirm="$emit('ask', $event)" />
      <GraphSlots :key="subject.id" variant="panel" kind="channel" :item="subject.item" />
    </template>
    <template v-else-if="subject?.kind === 'group'">
      <GroupDetails :view="view" :actions="actions" :group="subject.item" @confirm="$emit('ask', $event)" />
      <GraphSlots :key="subject.id" variant="panel" kind="group" :item="subject.item" />
    </template>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import GraphSlots from "@/ext/kinds/GraphSlots.vue"
import ChannelDetails from "@/features/graph/details/ChannelDetails.vue"
import ConfirmCard from "@/features/graph/details/ConfirmCard.vue"
import EdgeDetails from "@/features/graph/details/EdgeDetails.vue"
import GroupDetails from "@/features/graph/details/GroupDetails.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** A small card at a point of the canvas: a line, a group, a channel, or a question alone. */
const props = defineProps({
  view: { type: Object, required: true },
  actions: { type: Object, required: true },
  /** Point inside the canvas element (px) the card belongs to. */
  at: { type: Object, required: true },
  subject: { type: Object, default: null },
  request: { type: Object, default: null },
})
const emit = defineEmits(["close", "ask", "went"])

const { t } = useI18n()
const el = ref(null)
const height = ref(0)
const OFF = 14
const EDGE = 8

// A name on the card selects its node or line, which may lie out of view.
function onClick() {
  const id = props.view.selection?.id
  if (props.subject && id && id !== props.subject.id) emit("went", id)
}

let observer = null
onMounted(() => {
  if (typeof ResizeObserver === "undefined") return
  observer = new ResizeObserver(() => (height.value = el.value?.offsetHeight || 0))
  observer.observe(el.value)
})
onBeforeUnmount(() => observer?.disconnect())

const place = computed(() => ({
  left: `clamp(${EDGE}px, ${props.at.x + OFF}px, calc(100% - 18rem - ${EDGE}px))`,
  top: `clamp(${EDGE}px, ${props.at.y + OFF}px, calc(100% - ${height.value + EDGE}px))`,
}))
</script>
