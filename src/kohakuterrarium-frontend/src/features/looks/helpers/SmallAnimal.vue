<template>
  <span ref="root" class="small-animal" :style="{ width: `${width}px`, height: `${height}px`, backgroundImage: `url(&quot;${animal.url}&quot;)`, backgroundSize: `${animal.ms.length * 100}% 100%` }" aria-hidden="true" />
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watchEffect } from "vue"

import { onClock } from "@/features/looks/figure/clock"
import { watchInView } from "@/features/looks/figure/inView"
import { looksMove } from "@/features/looks/store/shown"
import { ANIMALS } from "@/features/looks/helpers/animals"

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
// Two of them do not beat in step.
const ahead = Math.random() * 3000

function draw(now) {
  const { ms } = animal.value
  let left = (now + ahead) % ms.reduce((a, b) => a + b, 0)
  let cell = 0
  while (left >= ms[cell]) left -= ms[cell++]
  show(cell)
  return now + ms[cell] - left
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
