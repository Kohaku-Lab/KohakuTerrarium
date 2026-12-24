<template>
  <div>
    <slot />
    <div v-if="count === null" class="invisible" aria-hidden="true" :data-test="`kept-place-${id}`">
      <div v-for="n in rows" :key="n" :class="touch ? 'min-h-14 border-b' : 'px-3 py-1.5 kt-text-body'">&nbsp;</div>
    </div>
  </div>
</template>

<script setup>
import { watch } from "vue"

/**
 * Keeps the place of rows that load after the first screen, so that nothing below them
 * moves: as many as this browser saw last, at first `expected`. `count` is how many
 * there are now, null until they are drawn. The rows themselves are the slot.
 */
const props = defineProps({
  id: { type: String, required: true },
  count: { type: Number, default: null },
  expected: { type: Number, default: 0 },
  touch: { type: Boolean, default: false },
})

const MOST = 8
const key = `kt.rows.${props.id}`

function seenLast() {
  try {
    const seen = parseInt(localStorage.getItem(key), 10)
    return seen >= 0 ? Math.min(seen, MOST) : props.expected
  } catch {
    return props.expected
  }
}
const rows = seenLast()

watch(
  () => props.count,
  (count) => {
    try {
      if (count !== null) localStorage.setItem(key, count)
    } catch {
      /* the next page begins with what is expected */
    }
  },
  { immediate: true },
)
</script>
