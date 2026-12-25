<template>
  <div class="kt-v2 kt-v2-canvas h-full w-full flex flex-col overflow-hidden" :data-studio-frame="frameId">
    <header v-if="$slots.head" class="kt-v2-line shrink-0 h-12 [@media(pointer:coarse)]:h-14 flex items-center gap-2 px-4 border-b">
      <slot name="head" />
    </header>

    <!-- Only a second open view (a module's doc beside its source) earns a strip. -->
    <TabStrip v-if="tabs && tabs.length > 1" :tabs="tabs" :active="activeTab" @select="$emit('tab:select', $event)" @close="$emit('tab:close', $event)" />

    <!-- Narrower than its columns need, the frame scrolls sideways. -->
    <div ref="body" class="flex-1 min-h-0 overflow-x-auto overflow-y-hidden">
      <Splitpanes class="h-full" :style="{ minWidth: `${needed}px` }" :dbl-click-splitter="false" @resized="onResize">
        <Pane v-if="hasLeft" :size="leftPct" :min-size="minLeftPct" :max-size="40">
          <div class="kt-v2-panel kt-v2-edge h-full overflow-hidden flex flex-col border-r">
            <slot name="left" />
          </div>
        </Pane>

        <Pane :size="mainPct">
          <div class="h-full overflow-hidden flex flex-col">
            <slot name="main" />
          </div>
        </Pane>

        <Pane v-if="hasRight" :size="rightPct" :min-size="minRightPct" :max-size="45">
          <div class="kt-v2-panel kt-v2-edge h-full overflow-hidden flex flex-col border-l">
            <slot name="right" />
          </div>
        </Pane>
      </Splitpanes>
    </div>

    <footer v-if="$slots.status" class="kt-v2-chrome kt-v2-line shrink-0 h-7 flex items-center gap-2 px-4 kt-text-caption whitespace-nowrap text-warm-500 border-t">
      <slot name="status" />
    </footer>
  </div>
</template>

<script setup>
import { Pane, Splitpanes } from "splitpanes"
import "./splitpanes.css"
import { computed, onBeforeUnmount, onMounted, ref, useSlots } from "vue"

import { useStudioUiStore } from "@/features/studio/store/ui"

import TabStrip from "./TabStrip.vue"

/** An editor page: a head, the main column, and where given a left pool, a right column and a status line; column widths persist per `frameId`. */
const props = defineProps({
  frameId: { type: String, required: true },
  /** Open views [{ id, label, icon?, dirty?, pinned? }]; the strip shows from two. */
  tabs: { type: Array, default: () => [] },
  activeTab: { type: String, default: "" },
  defaultLeft: { type: Number, default: 240 },
  defaultRight: { type: Number, default: 320 },
  minLeft: { type: Number, default: 160 },
  minRight: { type: Number, default: 220 },
  minMain: { type: Number, default: 340 },
})

defineEmits(["tab:select", "tab:close"])

const slots = useSlots()
const hasLeft = computed(() => !!slots.left)
const hasRight = computed(() => !!slots.right)

const ui = useStudioUiStore()

// Splitpanes sizes are percentages; pixel widths convert against the measured frame width.
const body = ref(null)
const measured = ref(1280)
const needed = computed(() => (hasLeft.value ? props.minLeft : 0) + props.minMain + (hasRight.value ? props.minRight : 0))
const containerWidth = computed(() => Math.max(measured.value, needed.value))
let observer = null
const widths = ref({ left: props.defaultLeft, right: props.defaultRight })

onMounted(() => {
  widths.value = ui.getColumns(props.frameId, {
    left: props.defaultLeft,
    right: props.defaultRight,
  })
  observer = new ResizeObserver(([entry]) => {
    measured.value = entry.contentRect.width || 1280
  })
  observer.observe(body.value)
})
onBeforeUnmount(() => observer?.disconnect())

/** The chosen widths of the side columns, less what the main column lacks of its least width. */
const shown = computed(() => {
  const left = hasLeft.value ? Math.max(widths.value.left, props.minLeft) : 0
  const right = hasRight.value ? Math.max(widths.value.right, props.minRight) : 0
  const spare = left + right - (needed.value - props.minMain)
  const lacking = Math.max(0, left + right + props.minMain - containerWidth.value)
  const kept = spare > 0 ? Math.max(0, 1 - lacking / spare) : 1
  const fit = (width, least) => (width ? least + (width - least) * kept : 0)
  return { left: fit(left, props.minLeft), right: fit(right, props.minRight) }
})
const leftPct = computed(() => toPct(shown.value.left))
const rightPct = computed(() => toPct(shown.value.right))
const mainPct = computed(() => 100 - leftPct.value - rightPct.value)
const minLeftPct = computed(() => toPct(props.minLeft))
const minRightPct = computed(() => toPct(props.minRight))

function toPct(px) {
  if (!px) return 0
  return Math.max(4, Math.min(50, (px / containerWidth.value) * 100))
}

function onResize(event) {
  if (!Array.isArray(event)) return
  const px = (pane) => Math.round((pane.size / 100) * containerWidth.value)
  widths.value = {
    left: hasLeft.value ? px(event[0]) : widths.value.left,
    right: hasRight.value ? px(event.at(-1)) : widths.value.right,
  }
  ui.setColumns(props.frameId, widths.value)
}
</script>

<style scoped>
:deep(.splitpanes__splitter) {
  background: transparent;
  position: relative;
  width: 4px;
  margin: 0 -2px;
  z-index: 5;
}
:deep(.splitpanes__splitter:hover) {
  background: var(--kg-wash-iolite);
}
:deep(.splitpanes__splitter:active) {
  background: var(--kg-edge-iolite);
}
</style>
