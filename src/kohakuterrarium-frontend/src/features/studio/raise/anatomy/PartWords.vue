<template>
  <span v-if="!part.lead && !part.lines.length" class="kt-text-body text-warm-400 dark:text-warm-500">{{ part.empty }}</span>
  <template v-else>
    <span v-if="part.lead" class="kt-text-body text-warm-800 dark:text-warm-100 line-clamp-3 [overflow-wrap:anywhere]">{{ part.lead }}</span>
    <span v-for="(line, at) in part.lines" :key="at" class="kt-text-body text-warm-600 dark:text-warm-300 line-clamp-3 [overflow-wrap:anywhere]">
      <span v-if="line.label" class="mr-1.5" :class="line.own ? 'font-medium text-iolite dark:text-iolite-light' : 'font-medium text-warm-800 dark:text-warm-100'">{{ line.label }}</span
      >{{ line.text }}
    </span>
  </template>
  <span v-if="part.from" class="kt-text-caption text-warm-500">{{ part.from }}</span>
</template>

<script setup>
/** The words of one part; a part without any is one quiet line. */
defineProps({ part: { type: Object, required: true } })
</script>
