<template>
  <span class="shrink-0 font-mono kt-text-caption" data-test="change-counts"
    ><span v-if="counts.added" class="text-sage-ink">+{{ counts.added }}</span
    ><template v-if="counts.added && counts.removed">&nbsp;</template><span v-if="counts.removed" class="text-coral-shadow dark:text-coral-light">−{{ counts.removed }}</span></span
  >
</template>

<script setup>
/** How many lines a change added and removed: `{added, removed}`. */
defineProps({ counts: { type: Object, required: true } })
</script>
