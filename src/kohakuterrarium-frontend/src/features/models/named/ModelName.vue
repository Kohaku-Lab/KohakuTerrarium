<template>
  <span class="min-w-0 max-w-full inline-flex overflow-hidden whitespace-pre align-bottom" dir="ltr"
    ><span v-if="front" class="kt-model-front min-w-0 shrink-[9999] truncate">{{ front }}</span
    ><span class="min-w-0 truncate">{{ parts[0] }}</span
    ><span class="shrink-0 max-w-full truncate">{{ parts[1] }}</span></span
  >
</template>

<script setup>
import { computed } from "vue"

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
</script>

<style scoped>
[data-gone~="provider"] .kt-model-front {
  display: none;
}
</style>
