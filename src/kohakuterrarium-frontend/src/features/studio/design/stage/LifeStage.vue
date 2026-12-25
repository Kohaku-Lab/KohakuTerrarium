<template>
  <section ref="stage" class="st-stage" :aria-label="label">
    <StageLines :stage="stage" :measure="measure" :of="of" />
    <div class="st-life" :class="near ? 'st-in' : 'st-out'">
      <div class="st-side">
        <header>
          <h3 class="kt-text-caption font-normal">{{ insTitle }}</h3>
          <slot name="ins-more" />
        </header>
        <ul class="st-ports" data-side="ins">
          <slot name="ins" />
        </ul>
      </div>
      <div class="st-it"><slot /></div>
      <div class="st-side">
        <header>
          <h3 class="kt-text-caption font-normal">{{ outsTitle }}</h3>
          <slot name="outs-more" />
        </header>
        <ul class="st-ports" data-side="outs">
          <slot name="outs" />
        </ul>
      </div>
    </div>
  </section>
</template>

<script setup>
import { ref } from "vue"

import StageLines from "@/features/studio/design/stage/StageLines.vue"
import { throughLines } from "@/features/studio/design/stage/ways"

/** What goes into something, the thing itself, and what comes out of it, with the lines between. */
defineProps({
  label: { type: String, required: true },
  insTitle: { type: String, required: true },
  outsTitle: { type: String, required: true },
  /** Another value when something stands or runs otherwise than before. */
  of: { type: String, default: "" },
  /** Whether one came nearer, from what it belongs to. */
  near: { type: Boolean, default: true },
})

/** As in design.css, where the columns come to stand under each other. */
const STACKED = 700

const stage = ref(null)

function measure(boxOf, el) {
  const stacked = el.clientWidth <= STACKED
  const ports = (side) => [...el.querySelectorAll(`[data-side="${side}"] .st-port`)].map((port, at) => boxOf(port, { id: `${side}-${at}`, on: port.classList.contains("is-on") }))
  const it = el.querySelector(stacked ? ".st-it" : ".st-fig, .st-tile")
  return throughLines({ ins: ports("ins"), it: boxOf(it), outs: ports("outs"), stacked })
}
</script>
