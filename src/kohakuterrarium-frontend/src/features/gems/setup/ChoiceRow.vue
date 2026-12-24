<template>
  <button type="button" role="radio" :aria-checked="picked" class="kt-v2-card kt-v2-b w-full min-h-11 px-3 py-2 flex items-start gap-2.5 text-left border" :class="picked ? '!border-iolite !bg-iolite/6' : 'hover:bg-warm-100/60 dark:hover:bg-warm-800/40'" @click="$emit('pick')">
    <span class="mt-[3px] w-4 h-4 shrink-0 rounded-full border border-solid flex items-center justify-center" :class="picked ? 'border-iolite' : 'border-warm-400 dark:border-warm-500'"><span v-if="picked" class="w-2 h-2 rounded-full bg-iolite-mark" /></span>
    <span class="flex-1 min-w-0">
      <span class="flex items-baseline gap-2"
        ><span class="flex-1 min-w-0 kt-text-body text-warm-800 dark:text-warm-100" :class="picked ? 'font-medium' : ''">{{ title }}</span
        ><span v-if="aside" class="shrink-0 kt-text-caption tabular-nums text-warm-600 dark:text-warm-400">{{ aside }}</span></span
      >
      <slot />
    </span>
  </button>
</template>

<script setup>
/** One of several choices, with room for more about it below. */
defineProps({
  title: { type: String, required: true },
  aside: { type: String, default: "" },
  picked: { type: Boolean, default: false },
})
defineEmits(["pick"])
</script>
