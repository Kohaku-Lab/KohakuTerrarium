<template>
  <section :aria-label="title || null">
    <header v-if="title || $slots.action" class="mb-2">
      <div class="flex items-center gap-3">
        <h3 v-if="title" class="flex-1 min-w-0 kt-text-micro uppercase tracking-wider text-warm-500">{{ title }}</h3>
        <slot name="action" />
      </div>
      <p v-if="description" class="kt-text-caption text-warm-500 mt-0.5 [text-wrap:pretty]">{{ description }}</p>
    </header>
    <div class="kt-v2-card divide-y divide-[var(--v2-line)] overflow-hidden"><slot /></div>
  </section>
</template>

<script setup>
/** A captioned card of settings rows (or any content) on one topic. */
defineProps({
  title: { type: String, default: "" },
  description: { type: String, default: "" },
})
</script>
