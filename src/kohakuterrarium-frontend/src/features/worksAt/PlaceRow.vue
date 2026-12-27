<template>
  <div class="flex items-center pr-1.5" :class="chosen ? 'bg-iolite/12' : 'hover:bg-warm-200/40 dark:hover:bg-warm-800/60'">
    <button type="button" role="radio" :aria-checked="chosen" class="flex-1 min-w-0 min-h-9 [@media(pointer:coarse)]:min-h-12 px-3 py-1.5 flex items-center gap-2.5 text-left bg-transparent border-none disabled:opacity-60" :disabled="disabled" :data-test="`place-${testId}`" @click="$emit('pick')">
      <span class="shrink-0 w-3.5 h-3.5 rounded-full border-2 border-solid flex items-center justify-center" :class="chosen ? 'border-iolite dark:border-iolite-light' : 'border-warm-400 dark:border-warm-500'"><span v-if="chosen" class="w-1.5 h-1.5 rounded-full bg-iolite dark:bg-iolite-light" /></span>
      <span class="shrink-0 text-warm-500" :class="icon" />
      <span class="min-w-0 flex-1">
        <span class="block truncate kt-text-body text-warm-800 dark:text-warm-100" :class="chosen ? 'font-medium' : ''">{{ signsShown(name) }}</span>
        <span v-if="detail" class="block truncate kt-text-caption text-warm-500" :title="signsShown(detail)">{{ signsShown(detail) }}</span>
      </span>
    </button>
    <slot />
  </div>
</template>

<script setup>
import { signsShown } from "@/design/format/signs"

/** One place of the list to choose from; the slot holds what can be done with it. */
defineProps({
  name: { type: String, required: true },
  detail: { type: String, default: "" },
  icon: { type: String, default: "" },
  chosen: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
  testId: { type: String, default: "" },
})
defineEmits(["pick"])
</script>
