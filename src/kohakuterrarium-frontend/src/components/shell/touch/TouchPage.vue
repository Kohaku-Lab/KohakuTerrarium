<template>
  <div class="kt-v2 kt-tap kt-touch-page kt-v2-chrome z-[1800] flex flex-col" :data-test="testId">
    <TouchHeader v-if="header" :title="title" :sub="sub" @back="$emit('back')">
      <template v-if="$slots.actions" #actions><slot name="actions" /></template>
    </TouchHeader>
    <div class="kt-v2-canvas flex-1 min-h-0" :class="scroll ? 'overflow-y-auto overscroll-contain' : 'flex flex-col overflow-hidden'"><slot /></div>
  </div>
</template>

<script setup>
import TouchHeader from "@/components/shell/touch/TouchHeader.vue"
import { useBackClose } from "@/composables/useBackClose"

/** A page of its own over the current one, header included: Back on screen and the browser's Back emit `back`. The body scrolls unless `scroll` is false. */
defineProps({
  title: { type: String, default: "" },
  sub: { type: String, default: "" },
  header: { type: Boolean, default: true },
  scroll: { type: Boolean, default: true },
  testId: { type: String, default: "touch-page" },
})
const emit = defineEmits(["back"])
useBackClose(() => emit("back"))
</script>
