<template>
  <div class="h-full min-h-0 overflow-auto" data-test="canvas-widget">
    <div v-if="!found" class="h-full flex items-center justify-center kt-text-caption text-warm-400">{{ t("chat.widget.gone") }}</div>
    <WidgetBlock v-else :widget="widget" :host="host" mode="inline" class="h-full" />
  </div>
</template>

<script setup>
import { computed } from "vue"

import WidgetBlock from "./WidgetBlock.vue"
import { findWidgetMessage, makeWidgetHost } from "./widgetHost.js"
import { widgetFromMessage } from "@/state/message/widgetModel.js"
import { useSharedT } from "@/platform/i18n/sharedT"

/** One widget drawn full size on the canvas, live from its chat message. */
const props = defineProps({
  store: { type: Object, required: true },
  eventId: { type: String, required: true },
  canvas: { type: Object, default: null },
})

const t = useSharedT()
const found = computed(() => findWidgetMessage(props.store, props.eventId))
const widget = computed(() => ({ ...widgetFromMessage(found.value.message), surface: "canvas" }))
const host = makeWidgetHost({
  store: props.store,
  tab: () => found.value?.tab || "",
  eventId: props.eventId,
  canvas: props.canvas,
})
</script>
