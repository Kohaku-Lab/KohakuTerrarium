<template>
  <div ref="pageEl" role="region" :aria-label="signsShown(title) || null" class="kt-v2 kt-tap kt-touch-page kt-v2-chrome z-[1800] flex flex-col" :style="z ? { zIndex: z } : null" :data-test="testId" @click.capture="onClick">
    <TouchHeader v-if="header" v-show="!cramped" :title="title" :sub="sub" :pill-except="pillExcept" @back="$emit('back')">
      <template v-if="$slots.title" #title><slot name="title" /></template>
      <template v-if="$slots.actions" #actions><slot name="actions" /></template>
    </TouchHeader>
    <div class="kt-v2-canvas flex-1 min-h-0" :class="scroll ? 'overflow-x-hidden overflow-y-auto overscroll-contain' : 'flex flex-col overflow-hidden'"><slot /></div>
  </div>
</template>

<script setup>
import { signsShown } from "@/design/format/signs"
import { inject, ref } from "vue"

import { useLayer } from "@/design/dom/useLayer"
import { LAYER_Z } from "@/design/sheet/layerZ"
import TouchHeader from "@/features/phone/TouchHeader.vue"
import { useCramped } from "@/features/phone/useCramped"
import { useBackClose } from "@/platform/navigation/useBackClose"
import { useOpeningTap } from "@/platform/navigation/useOpeningTap"

/** A page of its own over the current one, header included: Back on screen and the browser's Back emit `back`. The body scrolls unless `scroll` is false; `pillExcept` leaves out of the number what the page itself shows. */
defineProps({
  title: { type: String, default: "" },
  sub: { type: String, default: "" },
  header: { type: Boolean, default: true },
  scroll: { type: Boolean, default: true },
  pillExcept: { type: Function, default: null },
  testId: { type: String, default: "touch-page" },
})
const emit = defineEmits(["back"])
const z = inject(LAYER_Z, null)
const onClick = useOpeningTap()
const cramped = useCramped()
useBackClose(() => emit("back"))
const pageEl = ref(null)
useLayer(pageEl, { page: true, beside: "[data-beside-pages]" })
</script>
