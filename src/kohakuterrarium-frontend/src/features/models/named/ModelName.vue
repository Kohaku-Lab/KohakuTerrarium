<template>
  <span class="min-w-0 max-w-full inline-flex overflow-hidden whitespace-pre align-bottom font-mono" dir="ltr"
    ><span v-if="front" ref="frontEl" class="kt-model-front min-w-0 shrink-[9999] truncate">{{ front }}</span
    ><span ref="startEl" class="min-w-0 truncate" :style="closed(gaps[0])">{{ parts[0] }}</span
    ><span ref="endEl" class="shrink-0 max-w-full truncate" :style="closed(gaps[0] + gaps[1])" data-test="model-name-end">{{ parts[1] }}</span></span
  >
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

/**
 * The name of a model, `maker/` and what else stands before a slash included. Without room that
 * goes first, then the middle of the name: its end tells it from the others.
 */
const props = defineProps({ name: { type: String, required: true } })

const END = 12

const front = computed(() => props.name.slice(0, props.name.lastIndexOf("/") + 1))
const parts = computed(() => {
  const name = props.name.slice(front.value.length)
  const from = name.length - Math.min(END, Math.floor(name.length / 2))
  const sign = name.slice(from).search(/[-.:_ ]/)
  const at = sign < 0 ? from : from + sign
  return [name.slice(0, at), name.slice(at)]
})

const frontEl = ref(null)
const startEl = ref(null)
const endEl = ref(null)
// The part of a letter that stays empty behind the "…" of the front and of the start.
const gaps = ref([0, 0])
const closed = (gap) => (gap ? { transform: `translateX(${-gap}ch)` } : null)

function gapBehind(el, letter) {
  if (!el || !letter || el.scrollWidth <= el.clientWidth) return 0
  const letters = el.getBoundingClientRect().width / letter
  return letters < 1 ? 0 : letters % 1
}
function close() {
  // All letters are as wide as each other.
  const letter = endEl.value ? endEl.value.getBoundingClientRect().width / parts.value[1].length : 0
  const found = [gapBehind(frontEl.value, letter), gapBehind(startEl.value, letter)]
  if (found.join() !== gaps.value.join()) gaps.value = found
}

let sizes = null
function follow() {
  sizes?.disconnect()
  for (const el of [frontEl.value, startEl.value]) if (el) sizes?.observe(el)
  close()
}
onMounted(() => {
  if (typeof ResizeObserver !== "undefined") sizes = new ResizeObserver(close)
  follow()
})
watch(() => props.name, follow, { flush: "post" })
onBeforeUnmount(() => sizes?.disconnect())
</script>

<style scoped>
[data-gone~="provider"] .kt-model-front {
  display: none;
}
</style>
