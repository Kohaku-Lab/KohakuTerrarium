<template>
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 kt-safe [--kt-safe-pad:1rem]" @click.self="$emit('close')">
    <div class="bg-warm-50 dark:bg-warm-900 rounded-lg shadow-xl border border-solid border-warm-200 dark:border-warm-700 w-full max-w-2xl max-h-[min(90vh,100%)] flex flex-col overflow-hidden">
      <header class="flex items-center justify-between px-4 py-3 border-b border-warm-200 dark:border-warm-700">
        <h3 class="kt-text-body font-medium text-warm-800 dark:text-warm-200">
          <slot name="title" />
        </h3>
        <button class="i-carbon-close w-9 h-9 sm:w-5 sm:h-5 text-warm-400 hover:text-warm-700 flex items-center justify-center rounded sm:rounded-none hover:bg-warm-100 dark:hover:bg-warm-800 sm:hover:bg-transparent" @click="$emit('close')" />
      </header>
      <div class="flex-1 overflow-y-auto p-4">
        <slot />
      </div>
      <footer v-if="$slots.footer" class="px-4 py-3 border-t border-warm-200 dark:border-warm-700">
        <slot name="footer" />
      </footer>
    </div>
  </div>
</template>

<script setup>
import { onMounted, onUnmounted } from "vue"

import { useWindowBack } from "@/platform/navigation/windowBack"

const emit = defineEmits(["close"])
useWindowBack(() => emit("close"))

function onKey(e) {
  if (e.key === "Escape") {
    e.stopPropagation()
    // Bubble through emit
    document.dispatchEvent(new CustomEvent("kt:modal:escape"))
  }
}

onMounted(() => {
  if (typeof document !== "undefined") document.addEventListener("keydown", onKey)
})
onUnmounted(() => {
  if (typeof document !== "undefined") document.removeEventListener("keydown", onKey)
})
</script>
