<template>
  <span ref="box" class="kt-model-name relative min-w-0 max-w-full inline-block overflow-hidden whitespace-pre align-bottom font-mono" :class="{ 'is-short': short }" :data-short="short || null" dir="ltr" data-test="model-name"
    ><span class="kt-model-whole"
      ><span v-if="front" ref="frontEl" class="kt-model-front">{{ front }}</span
      ><span ref="nameEl">{{ own }}</span></span
    ></span
  >
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import { shortName } from "@/features/models/named/shortName"

/**
 * The name of a model, `maker/` and what else stands before a slash included. Without room that
 * goes first, then words of the name (`shortName.js`). The whole name stays what is read aloud.
 */
const props = defineProps({ name: { type: String, required: true } })

const front = computed(() => props.name.slice(0, props.name.lastIndexOf("/") + 1))
const own = computed(() => props.name.slice(front.value.length))

const box = ref(null)
const frontEl = ref(null)
const nameEl = ref(null)
const short = ref("")

function fit() {
  if (!box.value) return
  const width = (el) => el?.getBoundingClientRect().width || 0
  const [room, name] = [width(box.value), width(nameEl.value)]
  // Out of sight, or the whole of it fits.
  if (!room || !name || width(frontEl.value) + name <= room + 0.5) short.value = ""
  // All letters are as wide as each other.
  else short.value = shortName(own.value, Math.floor((room / name) * own.value.length + 0.05))
}

let sizes = null
onMounted(() => {
  if (typeof ResizeObserver !== "undefined") sizes = new ResizeObserver(fit)
  sizes?.observe(box.value)
  // Letters of a font that has just come are of another width.
  document.fonts?.addEventListener?.("loadingdone", fit)
  fit()
})
watch(() => props.name, fit, { flush: "post" })
onBeforeUnmount(() => {
  sizes?.disconnect()
  document.fonts?.removeEventListener?.("loadingdone", fit)
})
</script>

<style scoped>
[data-gone~="provider"] .kt-model-front {
  display: none;
}
.is-short > .kt-model-whole {
  opacity: 0;
}
/* What stands behind the name, as the arrow of a menu, stays beside it. */
.is-short::after {
  content: attr(data-short) / "";
  position: absolute;
  inset: 0 0 auto auto;
}
</style>
