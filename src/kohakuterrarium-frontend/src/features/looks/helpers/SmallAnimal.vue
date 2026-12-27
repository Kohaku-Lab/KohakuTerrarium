<template>
  <span ref="root" class="small-animal" :style="{ width: `${width}px`, height: `${height}px`, backgroundImage: `url(&quot;${animal.url}&quot;)`, backgroundSize: `${animal.ms.length * 100}% 100%` }" aria-hidden="true" />
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watchEffect } from "vue"

import { onClock } from "@/features/looks/figure/clock"
import { watchInView } from "@/features/looks/figure/inView"
import { looksMove } from "@/features/looks/store/shown"
import { ANIMALS, swims } from "@/features/looks/helpers/animals"

/** An axolotl or a fish that swims on the spot, or holds still in one picture. */
const props = defineProps({
  kind: { type: String, required: true },
  height: { type: Number, default: 28 },
  still: { type: Boolean, default: false },
})
const animal = computed(() => ANIMALS[props.kind])
const width = computed(() => Math.round((animal.value.width / animal.value.height) * props.height))
const root = ref(null)
const visible = ref(false)
const part = Math.random()

function draw(now) {
  const { cell, lasts } = swims(animal.value.ms, now, part)
  show(cell)
  return now + lasts
}
function show(cell) {
  if (root.value) root.value.style.backgroundPositionX = `${(cell / (animal.value.ms.length - 1)) * 100}%`
}
watchEffect(
  (onCleanup) => {
    if (!props.still && visible.value && looksMove.value) onCleanup(onClock(draw))
    else show(animal.value.still)
  },
  { flush: "post" },
)

let leave = () => {}
onMounted(() => (leave = watchInView(root.value, (seen) => (visible.value = seen))))
onBeforeUnmount(() => leave())
</script>

<style scoped>
.small-animal {
  display: block;
  flex: none;
  background-repeat: no-repeat;
}
</style>
