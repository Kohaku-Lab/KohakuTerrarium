<template>
  <div class="kt-v2-card divide-y divide-[var(--v2-line)] max-h-72 overflow-y-auto">
    <button v-for="row in rows" :key="row.id || row" type="button" class="w-full min-h-11 px-4 py-2 border-none bg-transparent text-left kt-text-body text-warm-800 dark:text-warm-100 hover:bg-warm-200/60 dark:hover:bg-warm-800/60 [overflow-wrap:anywhere]" :data-test="`setup-pick-${row.id || row}`" @click="$emit('pick', row.id || row)">{{ row.name || row }}</button>
  </div>
</template>

<script setup>
/** Names to pick one of: texts, or `{id, name}`. */
defineProps({ rows: { type: Array, required: true } })
defineEmits(["pick"])
</script>
