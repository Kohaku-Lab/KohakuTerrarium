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
 *
 * An element of a row that holds the name and is marked `data-name-holder` is then only as wide as
 * what is shown. To its row it still wants the room of the whole name.
 */
const props = defineProps({ name: { type: String, required: true } })

const front = computed(() => props.name.slice(0, props.name.lastIndexOf("/") + 1))
const own = computed(() => props.name.slice(front.value.length))

const box = ref(null)
const frontEl = ref(null)
const nameEl = ref(null)
const short = ref("")

let holder = null

/** Take from the holder what a name that fills `share` of the box leaves free. */
function hold(share) {
  if (!holder) return
  const laid = (el) => parseFloat(getComputedStyle(el).width) || 0
  const left = Math.ceil(laid(holder) - laid(box.value) * (1 - share))
  // A percentage counts in the layout, and not in what the holder wants of its row.
  holder.style.maxWidth = `calc(0% + ${left}px)`
}

function fit() {
  if (!box.value) return
  if (holder) holder.style.maxWidth = ""
  const width = (el) => el?.getBoundingClientRect().width || 0
  const [room, name] = [width(box.value), width(nameEl.value)]
  // Out of sight, or the whole of it fits.
  if (!room || !name || width(frontEl.value) + name <= room + 0.5) short.value = ""
  // All letters are as wide as each other.
  else {
    const letters = (room / name) * own.value.length
    short.value = shortName(own.value, Math.floor(letters + 0.05))
    hold(Math.min(1, short.value.length / letters))
  }
}

let sizes = null
let frame = 0
const again = () => (frame ||= requestAnimationFrame(() => ((frame = 0), fit())))
onMounted(() => {
  holder = box.value.closest("[data-name-holder]")
  if (typeof ResizeObserver !== "undefined") sizes = new ResizeObserver(again)
  // What stands beside the holder takes the room that it leaves, or gives it some.
  for (const el of [box.value, ...(holder?.parentElement.children || [])]) sizes?.observe(el)
  // Letters of a font that has just come are of another width.
  document.fonts?.addEventListener?.("loadingdone", fit)
  fit()
})
watch(() => props.name, fit, { flush: "post" })
onBeforeUnmount(() => {
  sizes?.disconnect()
  cancelAnimationFrame(frame)
  if (holder) holder.style.maxWidth = ""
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
.is-short::after {
  content: attr(data-short) / "";
  position: absolute;
  inset: 0 auto auto 0;
}
</style>
