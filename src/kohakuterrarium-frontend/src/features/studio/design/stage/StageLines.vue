<template>
  <svg class="st-wires" aria-hidden="true">
    <template v-for="one in ordered" :key="one.id">
      <path :class="{ 'is-on': one.on }" :d="one.path" />
      <circle :class="{ 'is-on': one.on }" :cx="one.dot[0]" :cy="one.dot[1]" r="3.5" />
      <path class="is-head" :class="{ 'is-on': one.on }" :d="one.head" />
    </template>
  </svg>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, onUpdated, shallowRef, watch } from "vue"

import { ownRect } from "@/platform/device/pageZoom"

/** The lines behind a stage, drawn from where its boxes are. `measure(boxOf, stage)` answers with lines of `ways.js`. */
const props = defineProps({
  /** The element of the stage. */
  stage: { type: Object, default: null },
  measure: { type: Function, required: true },
  /** Another value when something moved that does not change its size. */
  of: { type: [String, Number], default: "" },
})

const lines = shallowRef([])
// What runs is drawn over what does not.
const ordered = computed(() => [...lines.value].sort((a, b) => Number(!!a.on) - Number(!!b.on)))
let observer = null

function draw() {
  const { stage } = props
  if (!stage?.clientWidth) return
  // Without the scale of an entrance that is still playing.
  const all = ownRect(stage.getBoundingClientRect())
  const boxOf = (el, more = {}) => {
    if (!el) return null
    const box = ownRect(el.getBoundingClientRect())
    const [l, r, t, b] = [box.left - all.left, box.right - all.left, box.top - all.top, box.bottom - all.top]
    return { l, r, t, b, x: Math.round((l + r) / 2), y: Math.round((t + b) / 2), ...more }
  }
  const next = props.measure(boxOf, stage)
  if (JSON.stringify(next) !== JSON.stringify(lines.value)) lines.value = next
}
const later = () => nextTick(draw)

watch(
  () => props.stage,
  (stage) => {
    observer?.disconnect()
    if (!stage) return
    observer = new ResizeObserver(draw)
    observer.observe(stage)
    stage.addEventListener("animationend", draw)
    later()
  },
  { immediate: true },
)
watch(() => props.of, later)
onMounted(later)
onUpdated(later)
onBeforeUnmount(() => observer?.disconnect())
defineExpose({ draw })
</script>
