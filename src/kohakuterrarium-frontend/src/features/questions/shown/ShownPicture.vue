<template>
  <div class="h-full overflow-auto flex p-3 bg-warm-100 dark:bg-warm-950" data-test="shown-picture">
    <!-- The place is a part of the picture itself, so it holds at every size. -->
    <div ref="frame" class="relative m-auto max-w-full select-none touch-pan-y" :class="markable ? 'cursor-crosshair' : ''" @pointerdown="start" @pointermove="move" @pointerup="end" @pointercancel="from = null">
      <img :src="src" :alt="name" class="block max-w-full rounded shadow-sm" draggable="false" data-test="shown-image" />
      <span v-for="(mark, i) in marks" :key="i" class="kt-area" :style="boxOf(mark.at)"
        ><b class="kt-area-number">{{ mark.number }}</b></span
      >
      <span v-if="area" class="kt-area" :style="boxOf(area)" />
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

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
const frame = ref(null)
const from = ref(null)
const to = ref(null)

const area = computed(() => {
  if (!from.value || !to.value) return null
  const [x, y] = [Math.min(from.value.x, to.value.x), Math.min(from.value.y, to.value.y)]
  return { x, y, w: Math.abs(from.value.x - to.value.x), h: Math.abs(from.value.y - to.value.y) }
})
const boxOf = ({ x, y, w, h }) => ({ left: `${x}%`, top: `${y}%`, width: `${w}%`, height: `${h}%` })

function at(event) {
  const box = frame.value.getBoundingClientRect()
  const part = (now, start, size) => Math.round(Math.max(0, Math.min(100, ((now - start) / size) * 100)))
  return { x: part(event.clientX, box.left, box.width), y: part(event.clientY, box.top, box.height) }
}

function start(event) {
  if (!props.markable || event.button) return
  from.value = to.value = at(event)
  if (event.pointerType === "mouse") frame.value.setPointerCapture?.(event.pointerId)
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
