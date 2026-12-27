<template>
  <div ref="frameEl" class="kt-v2 fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" :style="above" role="dialog" aria-modal="true" :aria-labelledby="aboutId" @pointerdown.self="$emit('close')">
    <section :id="aboutId" class="kt-v2-float kt-v2-edge w-[min(420px,100%)] min-h-40 rounded-2xl border shadow-2xl flex"><slot /></section>
  </div>
</template>

<script setup>
import { ref, useId } from "vue"

import { useLayer } from "@/design/dom/useLayer"
import { useAboveSheet } from "@/design/sheet/layerZ"
import { useWindowBack } from "@/platform/navigation/windowBack"

/** What stands in for a dialog that is still loading or could not load. */
const emit = defineEmits(["close"])
const aboutId = useId()
const frameEl = ref(null)
const above = useAboveSheet()
useLayer(frameEl, { close: () => emit("close") })
useWindowBack(() => emit("close"))
</script>
