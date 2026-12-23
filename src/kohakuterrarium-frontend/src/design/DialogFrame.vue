<template>
  <div class="kt-v2 fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" role="dialog" aria-modal="true" @pointerdown.self="$emit('close')" @keydown.esc="$emit('close')">
    <section class="kt-v2-float kt-v2-edge w-[min(420px,100%)] min-h-40 rounded-2xl border shadow-2xl flex"><slot /></section>
  </div>
</template>

<script setup>
import { useWindowBack } from "@/platform/navigation/windowBack"

/** What stands in for a dialog that is still loading or could not load. */
const emit = defineEmits(["close"])
useWindowBack(() => emit("close"))
</script>
