<template>
  <PictureView ref="view" :src="src" :name="name" :drawing="/\.svg$/i.test(name)" :markable="markable" data-test="shown-image">
    <!-- The place is a part of the picture itself, so it holds at every size. -->
    <div class="absolute inset-0" :class="[markable ? 'cursor-crosshair' : '', view?.shown.larger ? '' : 'touch-pan-y']" @pointerdown="start" @pointermove="move" @pointerup="end" @pointercancel="from = null">
      <span v-for="(mark, i) in marks" :key="i" class="kt-area" :style="boxOf(mark.at)"
        ><b class="kt-area-number">{{ mark.number }}</b></span
      >
      <span v-if="area" class="kt-area" :style="boxOf(area)" />
    </div>
  </PictureView>
</template>

<script setup>
import { computed, ref } from "vue"

import PictureView from "@/features/pictures/PictureView.vue"

/** A picture; with `markable` a drag over it, or a click, emits `pick` with the area in percent, `{x, y, w, h}`. */
const props = defineProps({
  src: { type: String, required: true },
  name: { type: String, default: "" },
  marks: { type: Array, default: () => [] },
  markable: { type: Boolean, default: false },
})
const emit = defineEmits(["pick"])

// A press that hardly moves means the spot, shown as a small square.
const SPOT = 4
const view = ref(null)
const from = ref(null)
const to = ref(null)

const area = computed(() => {
  if (!from.value || !to.value) return null
  const [x, y] = [Math.min(from.value.x, to.value.x), Math.min(from.value.y, to.value.y)]
  return { x, y, w: Math.abs(from.value.x - to.value.x), h: Math.abs(from.value.y - to.value.y) }
})
const boxOf = ({ x, y, w, h }) => ({ left: `${x}%`, top: `${y}%`, width: `${w}%`, height: `${h}%` })

function at(event) {
  const box = view.value.frame.getBoundingClientRect()
  const part = (now, start, size) => Math.round(Math.max(0, Math.min(100, ((now - start) / size) * 100)))
  return { x: part(event.clientX, box.left, box.width), y: part(event.clientY, box.top, box.height) }
}

function start(event) {
  // The second finger of a pinch marks nothing.
  if (!event.isPrimary) from.value = null
  if (!props.markable || event.button || !event.isPrimary) return
  from.value = to.value = at(event)
  if (event.pointerType === "mouse") event.currentTarget.setPointerCapture?.(event.pointerId)
}

function move(event) {
  if (from.value) to.value = at(event)
}

function end() {
  const found = area.value
  from.value = null
  if (!found) return
  const spot = found.w < SPOT && found.h < SPOT
  const near = (n) => Math.max(0, Math.min(100 - SPOT, n - SPOT / 2))
  emit("pick", spot ? { x: near(found.x), y: near(found.y), w: SPOT, h: SPOT } : found)
}
</script>

<style scoped>
.kt-area {
  position: absolute;
  border: 2px solid var(--kg-mark-amber, #d4920a);
  border-radius: 0.25rem;
  pointer-events: none;
}
.kt-area-number {
  position: absolute;
  top: -0.625rem;
  left: -0.625rem;
  min-width: 1.25rem;
  padding: 0 0.25rem;
  border-radius: 0.625rem;
  background: var(--kg-mark-amber, #d4920a);
  color: #1c1917;
  font-size: var(--kt-fs-micro);
  line-height: 1.25rem;
  text-align: center;
}
</style>
